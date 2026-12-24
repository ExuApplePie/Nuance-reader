from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.engine import Engine
from engine.models import Phrase, Reading, ReadRequest
from parts.database import Database
from parts.llm import FakeClient
from parts.phrase_list import PhraseList
from parts.store import Store
from parts.trace import set_up_logging

ROOT = Path(__file__).resolve().parent.parent
LINE = "Oh, tell me about it. I was up until three."


def phrase(surface="tell me about it", reusable=True) -> Phrase:
    return Phrase(surface=surface, standard_form="I agree", meaning="agreement", reusable=reusable)


def reading(**changes) -> Reading:
    values = {
        "meaning": "I know what you mean.",
        "tone": "Casual",
        "phrases": [phrase()],
        "certainty": "clear",
        "alternatives": [],
        "question": "",
    }
    return Reading(**{**values, **changes})


def request(**changes) -> ReadRequest:
    return ReadRequest(**{"text": LINE, "explain_in": "ja", **changes})


def replies(*answers):
    """Give these answers in order. An exception is raised instead of returned."""
    queue = list(answers)

    def reply(prompt, schema):
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return FakeClient(reply)


@pytest.fixture
def app(tmp_path):
    """Everything the engine needs, in an empty folder. Call app.engine(client) to build one."""
    set_up_logging(tmp_path / "logs")
    database = Database(tmp_path / "test.db", ROOT / "migrations")
    phrases = PhraseList(database, tmp_path / "phrases.csv", max_hints=10)
    store = Store(database, tmp_path / "cards", "tester")
    return SimpleNamespace(
        folder=tmp_path,
        database=database,
        phrases=phrases,
        store=store,
        engine=lambda public, private=None: Engine(phrases, store, public, private),
    )
