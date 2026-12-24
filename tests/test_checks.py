"""A good place to start: each test is one small rule."""

from conftest import LINE, phrase, reading

from engine.checks import check_quotes, check_reading


def test_exact_quote_passes():
    assert check_quotes([phrase("tell me about it")], LINE) is None


def test_invented_quote_is_caught():
    assert "talk to me" in check_quotes([phrase("talk to me")], LINE)


def test_empty_quote_is_caught():
    assert check_quotes([phrase(" ")], LINE)


def test_complete_reading_passes():
    assert check_reading(reading(), LINE) is None


def test_empty_meaning_is_caught():
    assert check_reading(reading(meaning=" "), LINE)


def test_ambiguous_needs_an_alternative_and_a_question():
    assert check_reading(reading(certainty="ambiguous"), LINE)
    complete = reading(certainty="ambiguous", alternatives=["Tell me more"], question="Joking?")
    assert check_reading(complete, LINE) is None
