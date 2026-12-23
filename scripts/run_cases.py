"""Run every test line in data/cases through one model and write a report to judge.

    python scripts/run_cases.py
    python scripts/run_cases.py --model gemini-4-hydrogen --only ja

It uses one model with no fallback, so that every answer in a report is comparable.
"""

import argparse
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from try_gemini import MODELS, TIMEOUT_MS, Attempt, explain_with_fallback, make_client, misquotes

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent
# Each line is explained in the other language, because that is what a learner needs.
EXPLAIN_IN = {"ja": "en", "en": "ja"}
STOP_AFTER_FAILURES = 3


@dataclass
class Case:
    language: str
    text: str
    meaning: str
    before: str = ""
    speaker: str = ""
    tone: str = ""

    @property
    def context(self) -> str:
        speaker = f"(Speaker: {self.speaker})" if self.speaker else ""
        return "\n".join(part for part in (self.before, speaker) if part)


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


def report_section(number: int, case: Case, answer: Attempt | None, seconds: float) -> str:
    rows = [f"## {number}. {case.text}", ""]
    if case.before:
        rows.append(f"- **Before it:** {case.before}")
    if case.speaker:
        rows.append(f"- **Speaker:** {case.speaker}")
    rows += [f"- **True meaning:** {case.meaning}", f"- **True tone:** {case.tone or '-'}", ""]
    if answer is None:
        return "\n".join([*rows, f"**No answer** after {seconds:.1f} s.", ""])

    reading = answer.reading
    rows += [
        f"**AI meaning:** {reading.meaning}",
        "",
        f"**AI tone:** {reading.tone}",
        "",
        f"**AI certainty:** {reading.certainty} ({seconds:.1f} s)",
        "",
    ]
    rows += [f"- {p.surface} ({p.standard_form}): {p.meaning}" for p in reading.phrases]
    if misquotes(reading, case.text):
        rows += ["", "**Warning:** it quoted a phrase that is not in the line."]
    rows += ["", "Judge: [ ] right  [ ] partly right  [ ] wrong", "", "Notes:", ""]
    return "\n".join(rows)


def main() -> int:
    # Windows terminals do not always default to UTF-8, which Japanese needs.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Run the test lines and write a report to judge.")
    parser.add_argument("--model", default=MODELS[0])
    parser.add_argument("--only", choices=EXPLAIN_IN, help="run just one language")
    args = parser.parse_args()

    try:
        cases = [case for lang in EXPLAIN_IN if args.only in (None, lang) for case in load_cases(lang)]
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    if not cases:
        print("No test lines found. Add some in data/cases.", file=sys.stderr)
        return 1
    client = make_client(TIMEOUT_MS)
    if client is None:
        return 1

    started = datetime.now()
    report = ROOT / "results" / f"{started:%Y-%m-%d-%H%M%S}-{args.model}.md"
    report.parent.mkdir(exist_ok=True)
    text = f"# Test run: {args.model}\n\n{started:%Y-%m-%d %H:%M}, {len(cases)} lines\n\n"
    answered = failures_in_a_row = 0
    for number, case in enumerate(cases, start=1):
        print(f"\n{number}/{len(cases)}  {case.text}")
        start = time.perf_counter()
        answer = explain_with_fallback(
            client,
            [args.model],
            "minimal",
            case.text,
            case.context,
            EXPLAIN_IN[case.language],
            TIMEOUT_MS / 1000 + 2,
        )
        text += report_section(number, case, answer, time.perf_counter() - start) + "\n"
        # Saved after every line, so stopping early keeps what is done.
        report.write_text(text, encoding="utf-8")
        answered += answer is not None
        failures_in_a_row = 0 if answer else failures_in_a_row + 1
        if failures_in_a_row == STOP_AFTER_FAILURES:
            print(f"\nStopped after {STOP_AFTER_FAILURES} failures in a row. Try again later.")
            break

    print(f"\n{answered} of {len(cases)} lines answered. Report: {report.relative_to(ROOT)}")
    return 0 if answered == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
