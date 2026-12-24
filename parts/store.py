"""Saves what stays on this computer: lookups, feedback, events and relationship cards."""

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from parts.database import Database, utc_now

Verdict = Literal["right", "partly", "wrong"]


class Card(BaseModel):
    """Who you are talking to. Saved in data/cards, which Git ignores."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12], pattern=r"^[0-9a-f]{12}$")
    name: str = Field(min_length=1)
    closeness: Literal["close", "friendly", "not_close"]
    senior: Literal["them", "same", "me"]
    register_: Literal["casual", "polite", "formal"] = Field(alias="register")
    jokes: Literal["teasing", "light", "avoid"]
    avoid: str = ""

    model_config = {"populate_by_name": True}


class Event(BaseModel):
    """One step of a lookup. It has no field that could hold a message."""

    trace_id: str
    name: str
    created_at: str = Field(default_factory=utc_now)
    seconds: float = 0
    model: str = ""
    attempt: int = 0
    result: str = ""
    thinking_tokens: int = 0
    answer_tokens: int = 0


class Store:
    def __init__(self, database: Database, cards_folder: Path, person: str):
        self.database = database
        self.cards_folder = cards_folder
        self.person = person
        # Anything still marked "started" was cut off when the app closed.
        with database.connect() as db:
            db.execute("UPDATE lookups SET status = 'interrupted' WHERE status = 'started'")

    # Lookups

    def start_lookup(self, mode: str, input_json: str, trace_id: str, prompt_version: str) -> str:
        lookup_id = uuid.uuid4().hex
        with self.database.connect() as db:
            db.execute(
                "INSERT INTO lookups (id, person, mode, input, status, trace_id, prompt_version,"
                " created_at) VALUES (?, ?, ?, ?, 'started', ?, ?, ?)",
                (lookup_id, self.person, mode, input_json, trace_id, prompt_version, utc_now()),
            )
        return lookup_id

    def finish_lookup(
        self, lookup_id: str, result_json: str, failure: str, model: str, seconds: float
    ) -> None:
        with self.database.connect() as db:
            db.execute(
                "UPDATE lookups SET status = ?, result = ?, failure = ?, model = ?, seconds = ?"
                " WHERE id = ?",
                (
                    "failed" if failure else "finished",
                    result_json,
                    failure,
                    model,
                    seconds,
                    lookup_id,
                ),
            )

    def save_feedback(self, lookup_id: str, verdict: Verdict, correction: str = "") -> None:
        with self.database.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO feedback VALUES (?, ?, ?, ?, ?)",
                (lookup_id, self.person, verdict, correction, utc_now()),
            )

    # Events and the Health page

    def save_events(self, events: list[Event]) -> None:
        with self.database.connect() as db:
            db.executemany(
                "INSERT INTO events (trace_id, name, created_at, seconds, model, attempt, result,"
                " thinking_tokens, answer_tokens) VALUES (:trace_id, :name, :created_at, :seconds,"
                " :model, :attempt, :result, :thinking_tokens, :answer_tokens)",
                [event.model_dump() for event in events],
            )

    def recent_lookups(self, days: int = 7) -> list[dict]:
        """Newest first, without any message text."""
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT l.created_at, l.mode, l.status, l.failure, l.model, l.seconds, l.trace_id,"
                " f.verdict FROM lookups l LEFT JOIN feedback f ON f.lookup_id = l.id"
                " WHERE l.created_at >= ? ORDER BY l.created_at DESC",
                (since,),
            ).fetchall()
        return [dict(row) for row in rows]

    def report(self, trace_id: str) -> str:
        """Everything recorded about one lookup, safe to send to the other person."""
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM events WHERE trace_id = ? ORDER BY id", (trace_id,)
            ).fetchall()
        return json.dumps([dict(row) for row in rows], indent=2)

    def failing(self) -> bool:
        """True if the last three lookups all failed. Not having a paid service is no outage."""
        rows = [row for row in self.recent_lookups() if row["failure"] != "not_connected"]
        return [row["status"] for row in rows[:3]] == ["failed"] * 3

    # Relationship cards

    def cards(self) -> tuple[list[Card], list[str]]:
        """Every readable card, and a message for each broken file."""
        cards, problems = [], []
        for path in sorted(self.cards_folder.glob("*.yaml")):
            try:
                card = Card.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
                if card.id != path.stem:
                    raise ValueError("the id does not match the file name")
                cards.append(card)
            except ValidationError as error:
                problems.append(f"{path.name}: check {error.errors()[0]['loc'] or 'the file'}")
            except (yaml.YAMLError, UnicodeDecodeError, ValueError) as error:
                where = getattr(error, "problem_mark", None)
                line = f" near line {where.line + 1}" if where else ""
                problems.append(f"{path.name}: could not be read{line}")
        return sorted(cards, key=lambda card: card.name.casefold()), problems

    def card(self, person_id: str) -> Card | None:
        return next((card for card in self.cards()[0] if card.id == person_id), None)

    def save_card(self, card: Card) -> None:
        self.cards_folder.mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(card.model_dump(by_alias=True), allow_unicode=True, sort_keys=False)
        (self.cards_folder / f"{card.id}.yaml").write_text(text, encoding="utf-8")

    def delete_card(self, person_id: str) -> None:
        if self.card(person_id):
            (self.cards_folder / f"{person_id}.yaml").unlink()
