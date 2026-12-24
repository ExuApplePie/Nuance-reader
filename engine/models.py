"""The shapes that go in and out of the engine.

The classes marked "AI answer" are also the instructions to the AI: the field descriptions
are sent with the prompt. Every field is required, and an empty string means "none".
"""

from typing import Literal

from pydantic import BaseModel, Field

from parts.phrase_list import PhraseEntry

Language = Literal["en", "ja"]
LANGUAGE_NAMES: dict[Language, str] = {"en": "English", "ja": "Japanese"}
Certainty = Literal["clear", "likely", "ambiguous"]
Gap = Literal["none", "small", "large"]


# Requests


class ReadRequest(BaseModel):
    text: str
    context: list[str] = []
    speaker: str = ""
    explain_in: Language
    private: bool = False  # private text never goes to a free AI service
    remember: bool = True  # False for tests and demo mode: nothing is saved


class Draft(BaseModel):
    text: str
    intent: str
    recipient_id: str
    context: list[str] = []
    explain_in: Language
    remember: bool = True


# AI answers


class Phrase(BaseModel):
    surface: str = Field(description="Copied exactly, character for character, from the text")
    standard_form: str = Field(
        description="Dictionary form or plain equivalent, in the same language as the text."
        " Empty if there is none"
    )
    meaning: str = Field(description="What it does in this text")
    reusable: bool = Field(description="True if other people commonly say it")


class Reading(BaseModel):
    meaning: str = Field(description="What the whole line really means here, in one sentence")
    tone: str = Field(description="How it sounds, in one or two short sentences")
    phrases: list[Phrase] = Field(description="Slang, set phrases and contracted forms only")
    certainty: Certainty
    alternatives: list[str] = Field(
        description="Other ways to read the whole line. Empty unless certainty is ambiguous"
    )
    question: str = Field(
        description="One question whose answer would settle which reading is right."
        " Empty unless certainty is ambiguous"
    )


class Landing(BaseModel):
    """First call when checking a message: how it reads to the other person."""

    landing: str = Field(description="How the message will probably come across, in a few words")
    phrases: list[Phrase] = Field(description="The parts of the message that cause this")


class Comparison(BaseModel):
    """Second call: how far that is from what the writer meant."""

    gap: Gap
    reason: str = Field(description="Why it lands that way, in one or two sentences")
    rewrites: list[str] = Field(
        description="One or two versions closer to the intent, in the language of the message."
        " Empty if the gap is none"
    )


# Results


class DraftCheck(BaseModel):
    landing: str
    phrases: list[Phrase]
    gap: Gap
    reason: str
    rewrites: list[str]


class ReadResult(BaseModel):
    """Either a reading, or a failure code with whatever the phrase list knew."""

    request: ReadRequest
    reading: Reading | None = None
    failure: str = ""
    matches: list[PhraseEntry] = []
    new_phrases: list[PhraseEntry] = []
    model: str = ""
    lookup_id: str = ""


class DraftResult(BaseModel):
    draft: Draft
    check: DraftCheck | None = None
    failure: str = ""
    lookup_id: str = ""
