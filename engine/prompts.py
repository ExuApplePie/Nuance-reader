"""Fills in the templates in prompts/. Edit those files to change what the AI is told."""

import hashlib
from pathlib import Path
from string import Template

from engine.models import LANGUAGE_NAMES, Draft, ReadRequest
from parts.phrase_list import PhraseEntry
from parts.store import Card

FOLDER = Path(__file__).resolve().parent.parent / "prompts"
NOTHING = "(nothing given)"

CLOSENESS = {"close": "close", "friendly": "friendly", "not_close": "not close yet"}
SENIOR = {
    "them": "the reader is senior to the writer",
    "same": "they are on the same level",
    "me": "the writer is senior to the reader",
}
JOKES = {"teasing": "teasing is fine", "light": "light jokes are fine", "avoid": "better not to"}


def load(name: str) -> str:
    return (FOLDER / f"{name}.md").read_text(encoding="utf-8")


def version(*names: str) -> str:
    """Changes whenever the prompt files change, so results can be compared later."""
    text = "".join(load(name) for name in names)
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def read_prompt(request: ReadRequest, hints: list[PhraseEntry]) -> str:
    lines = [f"- {hint.text} ({hint.standard_form or '-'}): {hint.meaning}" for hint in hints]
    return Template(load("read")).substitute(
        language=LANGUAGE_NAMES[request.explain_in],
        hints="\n".join(lines) or "(none)",
        context="\n".join(request.context) or NOTHING,
        speaker=request.speaker or NOTHING,
        text=request.text,
    )


def landing_prompt(draft: Draft, card: Card) -> str:
    """Never mentions the intent, so the AI cannot read the message the way it was meant."""
    lines = [
        f"- Closeness: {CLOSENESS[card.closeness]}",
        f"- Seniority: {SENIOR[card.senior]}",
        f"- Usual way of talking: {card.register_}",
        f"- Jokes: {JOKES[card.jokes]}",
        f"- Avoid: {card.avoid or '(nothing special)'}",
    ]
    return Template(load("send_landing")).substitute(
        language=LANGUAGE_NAMES[draft.explain_in],
        card="\n".join(lines),
        context="\n".join(draft.context) or NOTHING,
        text=draft.text,
    )


def compare_prompt(draft: Draft, landing: str) -> str:
    return Template(load("send_compare")).substitute(
        language=LANGUAGE_NAMES[draft.explain_in],
        landing=landing,
        intent=draft.intent,
        text=draft.text,
    )
