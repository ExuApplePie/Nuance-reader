from conftest import ROOT

from parts.database import Database
from parts.phrase_list import COLUMNS, PhraseEntry, PhraseList, new_id


def entry(text, status="confirmed", **changes) -> PhraseEntry:
    values = {"id": new_id(), "text": text, "meaning": "m", "language": "en", "status": status}
    return PhraseEntry(**{**values, **changes})


def found(app, text):
    return [hint.text for hint in app.phrases.find(text)]


def test_only_confirmed_phrases_become_hints(app):
    app.phrases.add_new([entry("dunno", "new"), entry("had better")])
    assert found(app, "I dunno, you had better go") == ["had better"]


def test_variants_match_and_case_and_apostrophes_do_not_matter(app):
    app.phrases.add_new([entry("had better", variants=["'d better"])])
    assert found(app, "You’d Better go") == ["had better"]


def test_english_matches_whole_words_only(app):
    app.phrases.add_new([entry("low key")])
    assert found(app, "a yellow keyboard, slow key") == []


def test_longest_phrase_wins(app):
    app.phrases.add_new(
        [entry("じゃねえ", language="ja"), entry("言ってんじゃねえよ", language="ja")]
    )
    assert found(app, "勝手なこと言ってんじゃねえよ。") == ["言ってんじゃねえよ"]


def test_hints_are_limited(app):
    app.phrases.add_new([entry(f"word{n}") for n in range(15)])
    assert len(found(app, " ".join(f"word{n}" for n in range(15)))) == 10


def test_known_phrases_are_not_added_twice(app):
    app.phrases.add_new([entry("had better", variants=["'d better"])])
    assert (
        app.phrases.add_new([entry("Had Better"), entry("'d better"), entry("dunno")])[0].text
        == "dunno"
    )
    assert len(app.phrases.all()) == 2


def reopen(app) -> PhraseList:
    return PhraseList(app.database, app.folder / "phrases.csv", 10)


def test_changes_survive_a_restart(app):
    kept, removed = entry("っつーか", "new", language="ja", variants=["つーか"]), entry("dunno")
    app.phrases.add_new([kept, removed])
    app.phrases.confirm(kept.id, "tester")
    app.phrases.delete(removed.id)
    after = reopen(app).all()
    assert after == [kept.model_copy(update={"status": "confirmed", "confirmed_by": "tester"})]


def test_broken_rows_are_reported_and_never_deleted(app):
    path = app.folder / "phrases.csv"
    good = "a1,dunno,,,m,en,new,"
    broken = ["a1,same id,,,m,en,new,", "a2,wrong status,,,m,en,maybe,", "a3,too short"]
    path.write_text("\n".join([",".join(COLUMNS), good, *broken]) + "\n", encoding="utf-8")
    phrases = reopen(app)
    assert [e.text for e in phrases.all()] == ["dunno"]
    assert ["line 3" in phrases.problems[0], "line 4" in phrases.problems[1]] == [True, True]
    phrases.confirm("a1", "tester")
    assert all(row in path.read_text(encoding="utf-8-sig") for row in broken)


def test_the_shared_file_has_no_broken_rows(tmp_path):
    """Fails if a merge or a hand edit breaks data/phrases.csv."""
    copy = tmp_path / "phrases.csv"
    copy.write_bytes((ROOT / "data" / "phrases.csv").read_bytes())
    phrases = PhraseList(Database(tmp_path / "test.db", ROOT / "migrations"), copy, 10)
    assert phrases.problems == []
