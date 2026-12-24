from conftest import ROOT

from parts.database import Database
from parts.store import Card, Store

CARD = Card(
    name="新しい上司", closeness="not_close", senior="them", register="polite", jokes="avoid"
)


def test_cards_are_saved_and_deleted(app):
    app.store.save_card(CARD)
    assert app.store.card(CARD.id) == CARD
    app.store.delete_card(CARD.id)
    assert app.store.cards() == ([], [])


def test_a_broken_card_is_skipped_and_named(app):
    app.store.save_card(CARD)
    (app.store.cards_folder / "bad.yaml").write_text("name: [", encoding="utf-8")
    (app.store.cards_folder / "empty.yaml").write_text("", encoding="utf-8")
    cards, problems = app.store.cards()
    assert cards == [CARD]
    assert problems[0].startswith("bad.yaml") and problems[1].startswith("empty.yaml")


def test_lookups_cut_off_by_a_crash_are_marked(app):
    app.store.start_lookup("read", "{}", "trace", "v1")
    Store(app.database, app.store.cards_folder, "tester")
    assert app.store.recent_lookups()[0]["status"] == "interrupted"


def test_changing_your_mind_replaces_the_feedback(app):
    lookup = app.store.start_lookup("read", "{}", "trace", "v1")
    app.store.save_feedback(lookup, "wrong")
    app.store.save_feedback(lookup, "right")
    assert [row["verdict"] for row in app.store.recent_lookups()] == ["right"]


def test_opening_the_database_again_keeps_the_data(app):
    app.store.start_lookup("read", "{}", "trace", "v1")
    Database(app.database.path, ROOT / "migrations")
    assert len(app.store.recent_lookups()) == 1
