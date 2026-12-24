"""Prepared answers, so the app can be tried without a key. They are always labelled."""

from pydantic import BaseModel

from engine.models import Comparison, Landing, Phrase, Reading

JAPANESE_LINE = "っつーか、勝手なこと言ってんじゃねえよ。"
ENGLISH_LINE = "Oh, tell me about it. I was up until three."


def phrase(surface: str, standard_form: str, meaning: str) -> Phrase:
    return Phrase(surface=surface, standard_form=standard_form, meaning=meaning, reusable=True)


def reply(prompt: str, schema: type[BaseModel]) -> BaseModel:
    if schema is Landing:
        return Landing(landing="Example: a flat no to the whole idea", phrases=[])
    if schema is Comparison:
        return Comparison(
            gap="large",
            reason="Example: nothing in the message says that later would be fine.",
            rewrites=[
                "面白いアイデアだね！ただ、今月中はちょっと難しいかも。",
                "Great idea! Next month?",
            ],
        )
    if JAPANESE_LINE in prompt:
        return Reading(
            meaning="“Hey, quit saying whatever you like.”",
            tone="Rough and annoyed. Between close friends it can be half joking.",
            phrases=[
                phrase(
                    "っつーか", "というか", "“I mean, come on.” Brushes aside what was just said."
                ),
                phrase(
                    "言ってんじゃねえよ",
                    "言っているんじゃないよ",
                    "“Don’t go saying that,” not “you aren’t saying.”",
                ),
            ],
            certainty="likely",
            alternatives=[],
            question="",
        )
    if ENGLISH_LINE in prompt:
        return Reading(
            meaning="「ほんと、それな。私なんて3時まで起きてたよ。」",
            tone="くだけた共感。「私も同じで大変だった」という気持ち。",
            phrases=[
                phrase(
                    "tell me about it",
                    "I totally agree",
                    "「ほんとそれ」という強い同意。質問やお願いではない。",
                )
            ],
            certainty="clear",
            alternatives=[],
            question="",
        )
    return Reading(
        meaning="Example answer / 見本の答え",
        tone="Example / 見本",
        phrases=[],
        certainty="ambiguous",
        alternatives=["Another reading / 別の意味"],
        question="Is the speaker joking? / 冗談で言っていますか？",
    )
