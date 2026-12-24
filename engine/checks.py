"""Plain code that checks an AI answer before anyone sees it.

Each check returns None if the answer is fine, or a sentence saying what is wrong.
That sentence is sent back to the AI when we ask once more.
"""

from engine.models import Comparison, Landing, Phrase, Reading


def check_quotes(phrases: list[Phrase], text: str) -> str | None:
    """Every phrase must be copied word for word. Anything else was invented."""
    for phrase in phrases:
        if not phrase.surface.strip() or phrase.surface not in text:
            return f'The phrase "{phrase.surface}" is not in the text. Copy phrases exactly.'
    return None


def check_reading(reading: Reading, text: str) -> str | None:
    if not reading.meaning.strip() or not reading.tone.strip():
        return "The meaning and tone cannot be empty."
    if reading.certainty == "ambiguous" and not (reading.alternatives and reading.question):
        return "An ambiguous answer needs at least one alternative and one question."
    return check_quotes(reading.phrases, text)


def check_landing(landing: Landing, text: str) -> str | None:
    if not landing.landing.strip():
        return "The landing cannot be empty."
    return check_quotes(landing.phrases, text)


def check_comparison(comparison: Comparison) -> str | None:
    if comparison.gap != "none" and not any(r.strip() for r in comparison.rewrites):
        return "Suggest at least one rewrite when there is a gap."
    return None
