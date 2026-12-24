"""Run every test line in data/cases and write a report to judge.

    python scripts/run_cases.py
    python scripts/run_cases.py --model gemini-4-hydrogen --only ja

It calls the same engine as the app, and the report says which model answered.
With --model, every answer comes from that model, which is fairer for comparing models.
Nothing is saved to the app's history or phrase list.
"""

import argparse
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.engine import Engine
from engine.models import ReadRequest, ReadResult
from parts.config import ROOT, load_settings, tomllib
from parts.database import Database
from parts.llm import GeminiClient
from parts.phrase_list import PhraseList
from parts.store import Store

# Each line is explained in the other language, because that is what a learner needs.
EXPLAIN_IN = {"ja": "en", "en": "ja"}
STOP_AFTER_FAILURES = 3
# Lines sent at the same time. More is faster, but reaches the free per-minute limit sooner.
LINES_AT_ONCE = 3


@dataclass
class Case:
    language: str
    text: str
    meaning: str
    before: str = ""
    speaker: str = ""
    tone: str = ""


def load_cases(language: str) -> list[Case]:
    path = ROOT / "data" / "cases" / f"{language}.toml"
    try:
        # utf-8-sig also accepts files saved by older versions of Notepad.
        entries = tomllib.loads(path.read_text(encoding="utf-8-sig")).get("case", [])
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"{path.name} could not be read: {error}") from error

    cases = []
    for number, entry in enumerate(entries, start=1):
        if not entry.get("text", "").strip():
            continue
        if not entry.get("meaning", "").strip():
            raise ValueError(f"{path.name}, case {number}: add the true meaning before running it")
        try:
            cases.append(Case(language=language, **entry))
        except TypeError as error:
            raise ValueError(f"{path.name}, case {number}: unknown field ({error})") from error
    return cases


def report_section(number: int, case: Case, result: ReadResult, seconds: float) -> str:
    rows = [f"## {number}. {case.text}", ""]
    if case.before:
        rows.append(f"- **Before it:** {case.before}")
    if case.speaker:
        rows.append(f"- **Speaker:** {case.speaker}")
    rows += [f"- **True meaning:** {case.meaning}", f"- **True tone:** {case.tone or '-'}", ""]
    reading = result.reading
    if reading is None:
        why = f"**No answer** after {seconds:.1f} s ({result.failure})."
        return "\n".join([*rows, why, ""])

    rows += [
        f"**AI meaning:** {reading.meaning}",
        "",
        f"**AI tone:** {reading.tone}",
        "",
        f"**AI certainty:** {reading.certainty} ({result.model}, {seconds:.1f} s)",
        "",
    ]
    rows += [f"- Or: {other}" for other in reading.alternatives]
    rows += [f"- {p.surface} ({p.standard_form or '-'}): {p.meaning}" for p in reading.phrases]
    rows += ["", "Judge: [ ] right  [ ] partly right  [ ] wrong", "", "Notes:", ""]
    return "\n".join(rows)


def main() -> int:
    # Windows terminals do not always default to UTF-8, which Japanese needs.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Run the test lines and write a report to judge.")
    parser.add_argument("--model", help="use only this model, with no fallback")
    parser.add_argument("--only", choices=EXPLAIN_IN, help="run just one language")
    args = parser.parse_args()

    try:
        cases = [
            case for lang in EXPLAIN_IN if args.only in (None, lang) for case in load_cases(lang)
        ]
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    if not cases:
        print("No test lines found. Add some in data/cases.", file=sys.stderr)
        return 1
    settings = load_settings()
    if not settings.gemini_api_key:
        print("No API key found. Copy .env.example to .env and add your key.", file=sys.stderr)
        return 1
    if args.model:
        settings.gemini.models = [args.model]
    client = GeminiClient(settings.gemini_api_key, settings.gemini)

    # Confirmed phrases are used as hints, like in the app, but from a temporary database.
    with tempfile.TemporaryDirectory() as folder:
        database = Database(Path(folder) / "test.db", ROOT / "migrations")
        phrases = PhraseList(database, ROOT / "data" / "phrases.csv", settings.phrases.max_hints)
        store = Store(database, Path(folder) / "cards", settings.person)
        return run_all(Engine(phrases, store, client), cases, args.model or "fallback")


def run_all(engine: Engine, cases: list[Case], name: str) -> int:
    def run(number: int, case: Case) -> tuple[bool, str]:
        start = time.perf_counter()
        result = engine.read(
            ReadRequest(
                text=case.text,
                context=[case.before] if case.before else [],
                speaker=case.speaker,
                explain_in=EXPLAIN_IN[case.language],
                remember=False,
            )
        )
        seconds = time.perf_counter() - start
        outcome = result.failure or f"answered by {result.model}"
        print(
            f"{number}/{len(cases)}  {seconds:4.1f} s, {outcome}: {case.text}\n", end="", flush=True
        )
        return result.reading is not None, report_section(number, case, result, seconds)

    started = datetime.now()
    report = ROOT / "results" / f"{started:%Y-%m-%d-%H%M%S}-{name}.md"
    report.parent.mkdir(exist_ok=True)
    heading = f"# Test run: {name}\n\n{started:%Y-%m-%d %H:%M}, {len(cases)} lines\n"
    sections: dict[int, str] = {}
    answered = failures_in_a_row = 0
    # Each line is its own request, so lines cannot influence each other.
    with ThreadPoolExecutor(LINES_AT_ONCE) as pool:
        jobs = {
            pool.submit(run, number, case): number for number, case in enumerate(cases, start=1)
        }
        for job in as_completed(jobs):
            ok, sections[jobs[job]] = job.result()
            # Saved after every line, so stopping early keeps what is done.
            done = [sections[n] for n in sorted(sections)]
            report.write_text("\n".join([heading, *done]), encoding="utf-8")
            answered += ok
            failures_in_a_row = 0 if ok else failures_in_a_row + 1
            if failures_in_a_row == STOP_AFTER_FAILURES:
                print(f"Stopping after {STOP_AFTER_FAILURES} failures in a row. Try again later.")
                pool.shutdown(wait=False, cancel_futures=True)
                break

    print(f"\n{answered} of {len(cases)} lines answered. Report: {report.relative_to(ROOT)}")
    return 0 if answered == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
