"""The shared phrase list.

data/phrases.csv is the copy we share through Git. It is loaded into SQLite when the app
starts, and written back whenever the list changes. The app itself only reads SQLite.
"""

import csv
import io
import os
import re
import threading
import unicodedata
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from parts.database import Database, utc_now

COLUMNS = [
    "id",
    "text",
    "variants",
    "standard_form",
    "meaning",
    "language",
    "status",
    "confirmed_by",
]


class PhraseEntry(BaseModel):
    id: str
    text: str
    variants: list[str] = []
    standard_form: str = ""
    meaning: str
    language: Literal["en", "ja"]
    status: Literal["new", "confirmed"] = "new"
    confirmed_by: str = ""

    @property
    def spellings(self) -> list[str]:
        return [self.text, *self.variants]


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def normalize(text: str) -> str:
    """Ignore differences in case, full or half width, and curly or straight apostrophes."""
    return unicodedata.normalize("NFKC", text).replace("\u2019", "'").casefold().strip()


def spans(spelling: str, text: str, language: str) -> list[tuple[int, int]]:
    """Where a spelling appears in the text. Both must already be normalized."""
    pattern = re.escape(spelling)
    if language == "en":  # "dunno" must not match inside "dunnock"
        before = r"(?<!\w)" if spelling[:1].isalnum() else ""  # but "'d better" follows a word
        pattern = rf"{before}{pattern}(?!\w)"
    return [match.span() for match in re.finditer(pattern, text)]


class PhraseList:
    def __init__(self, database: Database, csv_path: Path, max_hints: int):
        self.database = database
        self.csv_path = csv_path
        self.max_hints = max_hints
        self.problems: list[str] = []  # broken rows, for the app to show
        self._broken_rows: list[list[str]] = []
        self._lock = threading.RLock()
        self._import()

    # Used by the engine

    def find(self, text: str) -> list[PhraseEntry]:
        """Confirmed phrases that appear in the text, longest first, for use as hints."""
        haystack = normalize(text)
        found = []
        for entry in self.all():
            if entry.status != "confirmed":
                continue
            for spelling in entry.spellings:
                for start, end in spans(normalize(spelling), haystack, entry.language):
                    found.append((start, end, entry))
        found.sort(key=lambda match: match[0] - match[1])

        hints: dict[str, PhraseEntry] = {}
        taken: list[tuple[int, int]] = []
        for start, end, entry in found:
            if len(hints) == self.max_hints:
                break
            if any(start >= a and end <= b for a, b in taken):
                continue  # already covered by a longer phrase
            taken.append((start, end))
            hints[entry.id] = entry
        if hints:
            marks = ",".join("?" * len(hints))
            with self.database.connect() as db:
                db.execute(
                    f"UPDATE phrases SET last_matched = ? WHERE id IN ({marks})",
                    [utc_now(), *hints],
                )
        return list(hints.values())

    def add_new(self, entries: list[PhraseEntry]) -> list[PhraseEntry]:
        """Save phrases we do not have yet, and return the ones that were saved."""
        with self._lock:
            known = {normalize(s) for entry in self.all() for s in entry.spellings}
            added = []
            for entry in entries:
                if entry.text.strip() and normalize(entry.text) not in known:
                    known.update(normalize(s) for s in entry.spellings)
                    added.append(entry)
            if added:
                with self.database.connect() as db:
                    start = db.execute("SELECT COALESCE(MAX(position), 0) FROM phrases")
                    position = start.fetchone()[0]
                    for offset, entry in enumerate(added, start=1):
                        self._insert(db, entry, position + offset)
                self._export()
            return added

    # Used by the Phrase list page

    def all(self) -> list[PhraseEntry]:
        with self.database.connect() as db:
            rows = db.execute("SELECT * FROM phrases ORDER BY position").fetchall()
        return [
            PhraseEntry(**{**dict(row), "variants": split_variants(row["variants"])})
            for row in rows
        ]

    def confirm(self, entry_id: str, person: str) -> None:
        self._change(
            "UPDATE phrases SET status = 'confirmed', confirmed_by = ? WHERE id = ?",
            (person, entry_id),
        )

    def update(self, entry: PhraseEntry) -> None:
        self._change(
            "UPDATE phrases SET text = ?, variants = ?, standard_form = ?, meaning = ?,"
            " language = ?, status = ?, confirmed_by = ? WHERE id = ?",
            (
                entry.text,
                "|".join(entry.variants),
                entry.standard_form,
                entry.meaning,
                entry.language,
                entry.status,
                entry.confirmed_by,
                entry.id,
            ),
        )

    def delete(self, entry_id: str) -> None:
        self._change("DELETE FROM phrases WHERE id = ?", (entry_id,))

    # Keeping SQLite and the CSV file in step

    def _change(self, sql: str, values: tuple) -> None:
        with self._lock:
            with self.database.connect() as db:
                db.execute(sql, values)
            self._export()

    def _insert(self, db, entry: PhraseEntry, position: int, last_matched: str = "") -> None:
        db.execute(
            "INSERT INTO phrases VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                entry.id,
                position,
                entry.text,
                "|".join(entry.variants),
                entry.standard_form,
                entry.meaning,
                entry.language,
                entry.status,
                entry.confirmed_by,
                last_matched,
            ),
        )

    def _import(self) -> None:
        # utf-8-sig, so that Excel shows Japanese correctly when someone opens the file.
        text = self.csv_path.read_text(encoding="utf-8-sig") if self.csv_path.exists() else ""
        reader = csv.reader(io.StringIO(text, newline=""))
        header = next(reader, COLUMNS)
        if header != COLUMNS:
            raise ValueError(f"{self.csv_path.name} must start with: {','.join(COLUMNS)}")
        entries: dict[str, PhraseEntry] = {}
        for row in reader:
            if not row:
                continue
            problem = None
            if len(row) != len(COLUMNS):
                problem = f"expected {len(COLUMNS)} columns, found {len(row)}"
            else:
                values = dict(zip(COLUMNS, row, strict=True))
                try:
                    entry = PhraseEntry(
                        **{**values, "variants": split_variants(values["variants"])}
                    )
                except ValidationError as error:
                    problem = "check the column " + str(error.errors()[0]["loc"][0])
                else:
                    if not entry.id or not entry.text:
                        problem = "id and text cannot be empty"
                    elif entry.id in entries:
                        problem = f"the id {entry.id} is used twice"
            if problem:
                # Skip the row, but keep it so that saving does not delete it.
                self._broken_rows.append(row)
                self.problems.append(f"{self.csv_path.name}, line {reader.line_num}: {problem}")
            else:
                entries[entry.id] = entry
        with self.database.connect() as db:
            matched = dict(tuple(row) for row in db.execute("SELECT id, last_matched FROM phrases"))
            db.execute("DELETE FROM phrases")
            for position, entry in enumerate(entries.values(), start=1):
                self._insert(db, entry, position, matched.get(entry.id, ""))

    def _export(self) -> None:
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(COLUMNS)
        for entry in self.all():
            values = {**entry.model_dump(), "variants": "|".join(entry.variants)}
            writer.writerow([values[column] for column in COLUMNS])
        writer.writerows(self._broken_rows)
        # Write a new file, then swap it in, so a crash cannot leave half a list.
        temporary = self.csv_path.with_suffix(".tmp")
        temporary.write_text(output.getvalue(), encoding="utf-8-sig", newline="")
        os.replace(temporary, self.csv_path)


def split_variants(text: str) -> list[str]:
    return [part.strip() for part in text.split("|") if part.strip()]
