import pytest
from conftest import LINE, phrase, reading, replies, request

from engine.models import Comparison, Draft, Landing
from parts.llm import ModelError
from parts.phrase_list import PhraseEntry
from parts.store import Card


def events(app) -> list[str]:
    with app.database.connect() as db:
        return [row["name"] for row in db.execute("SELECT name FROM events ORDER BY id")]


def test_read_returns_a_reading_and_saves_new_phrases(app):
    result = app.engine(replies(reading())).read(request())
    assert result.reading.meaning == "I know what you mean."
    assert [p.text for p in result.new_phrases] == ["tell me about it"]
    assert app.phrases.all()[0].status == "new"
    assert app.store.recent_lookups()[0]["status"] == "finished"
    assert events(app) == ["phrase_list", "model_call", "phrase_added", "lookup_finished"]


def test_one_off_phrases_are_not_saved(app):
    engine = app.engine(replies(reading(phrases=[phrase(reusable=False)])))
    assert engine.read(request()).new_phrases == []


def test_confirmed_phrases_are_sent_as_hints(app):
    app.phrases.add_new(
        [PhraseEntry(id="1", text="tell me about it", meaning="HINT", language="en")]
    )
    client = replies(reading(), reading())
    app.engine(client).read(request())
    app.phrases.confirm("1", "tester")
    app.engine(client).read(request())
    assert ["HINT" in prompt for prompt in client.prompts] == [False, True]


def test_a_bad_answer_is_sent_back_once_with_the_reason(app):
    client = replies(reading(phrases=[phrase("invented")]), reading())
    assert app.engine(client).read(request()).reading
    assert '"invented" is not in the text' in client.prompts[1]
    assert events(app).count("check_failed") == 1


def test_two_bad_answers_are_not_shown_or_saved(app):
    bad = reading(phrases=[phrase("invented")])
    client = replies(bad, bad)
    result = app.engine(client).read(request())
    assert (result.reading, result.failure, len(client.prompts)) == (None, "bad_answer", 2)
    assert app.phrases.all() == []


@pytest.mark.parametrize("reason", ["busy", "timeout", "limit", "key", "offline"])
def test_a_failure_still_shows_phrase_list_matches(app, reason):
    known = PhraseEntry(
        id="1", text="tell me about it", meaning="m", language="en", status="confirmed"
    )
    app.phrases.add_new([known])
    result = app.engine(replies(ModelError(reason))).read(request())
    assert (result.failure, result.matches) == (reason, [known])
    assert app.store.recent_lookups()[0]["failure"] == reason


def test_three_failures_in_a_row_raise_the_banner(app):
    engine = app.engine(replies(*[ModelError("busy")] * 3, reading()))
    engine.read(request())
    engine.read(request())
    assert not app.store.failing()
    engine.read(request())
    assert app.store.failing()
    engine.read(request())
    assert not app.store.failing()


# Privacy


def test_private_text_never_reaches_the_public_client(app):
    public = replies()
    result = app.engine(public).read(request(private=True))
    assert (result.failure, public.prompts) == ("not_connected", [])


def test_private_phrases_are_not_added_to_the_shared_list(app):
    result = app.engine(replies(), replies(reading())).read(request(private=True))
    assert result.reading and app.phrases.all() == []


def test_logs_and_events_never_hold_the_message(app):
    marker = "zebra-marker"
    text = f"{LINE} {marker}"
    bad = reading(phrases=[phrase(f"{marker}!")], meaning=marker)
    engine = app.engine(replies(ModelError("busy"), bad, bad, reading(meaning=marker)))
    for _ in range(3):
        engine.read(request(text=text, context=[marker], speaker=marker))
    log = (app.folder / "logs" / "app.log").read_text(encoding="utf-8")
    with app.database.connect() as db:
        rows = str([tuple(row) for row in db.execute("SELECT * FROM events")])
    assert "lookup_failed" in log and "model_call" in rows
    assert marker not in log and marker not in rows


def test_nothing_is_saved_when_remember_is_off(app):
    app.engine(replies(reading())).read(request(remember=False))
    assert (app.phrases.all(), app.store.recent_lookups(), events(app)) == ([], [], [])


# Check a message


CARD = Card(
    id="0123456789ab",
    name="Friend",
    closeness="close",
    senior="same",
    register="casual",
    jokes="teasing",
)
DRAFT = Draft(text="無理だと思う。", intent="SECRET INTENT", recipient_id=CARD.id, explain_in="en")
LANDS = Landing(landing="A flat no", phrases=[phrase("無理")])


def test_the_first_call_never_sees_the_intent(app):
    app.store.save_card(CARD)
    gap = Comparison(gap="large", reason="It sounds final.", rewrites=["今月は難しいかも。"])
    private = replies(LANDS, gap)
    result = app.engine(replies(), private).check_draft(DRAFT)
    assert (result.check.landing, result.check.gap) == ("A flat no", "large")
    assert ["SECRET INTENT" in prompt for prompt in private.prompts] == [False, True]
    assert "teasing is fine" in private.prompts[0]


def test_no_rewrites_when_the_draft_is_fine(app):
    app.store.save_card(CARD)
    fine = Comparison(gap="none", reason="It matches.", rewrites=["not needed"])
    assert app.engine(replies(), replies(LANDS, fine)).check_draft(DRAFT).check.rewrites == []


def test_drafts_are_never_sent_to_the_public_client(app):
    app.store.save_card(CARD)
    public = replies()
    assert app.engine(public).check_draft(DRAFT).failure == "not_connected"
    assert public.prompts == []
