"""Tests how GeminiClient handles slow and failing models, without calling Google."""

import time

import httpx2
import pytest
from conftest import reading
from google.genai import errors

from engine.models import Reading
from parts.config import GeminiSettings
from parts.llm import GeminiClient, ModelError

GOOD = reading().model_dump_json()


def api_error(code):
    return errors.APIError(code, {"error": {"message": "x", "status": "x"}})


def make(plan: dict):
    """plan maps a model to its replies: (seconds to wait, text or exception)."""
    settings = GeminiSettings(
        models=["one", "two"],
        thinking="minimal",
        minimal_thinking_models=["one"],
        next_model_after_s=0.1,
        retry_waits_s=[0.02, 0.04],
        timeout_s=1,
    )
    client = GeminiClient("key", settings)
    calls = []

    def call(model, prompt, schema):
        calls.append(model)
        steps = plan[model]
        wait, answer = steps.pop(0) if len(steps) > 1 else steps[0]
        time.sleep(wait)
        if isinstance(answer, Exception):
            raise answer
        return answer, 0, 0

    client._call = call
    return client, calls


def ask(client):
    return client.ask("prompt", Reading, lambda name, **fields: None)


def test_a_quick_answer_uses_one_model():
    client, calls = make({"one": [(0, GOOD)]})
    assert ask(client).model == "one" and calls == ["one"]


def test_a_slow_model_brings_in_the_next_and_the_winner_goes_first_next_time():
    client, calls = make({"one": [(0.5, GOOD)], "two": [(0, GOOD)]})
    assert ask(client).model == "two"
    assert ask(client).model == "two"
    assert calls == ["one", "two", "two"]


def test_a_failed_model_brings_in_the_next_at_once():
    client, _ = make({"one": [(0, api_error(503))], "two": [(0, GOOD)]})
    start = time.perf_counter()
    assert ask(client).model == "two"
    assert time.perf_counter() - start < 0.1


def test_busy_models_are_retried_twice():
    client, calls = make({"one": [(0, api_error(503))], "two": [(0, api_error(503))]})
    with pytest.raises(ModelError, match="busy"):
        ask(client)
    assert sorted(calls) == ["one"] * 3 + ["two"] * 3


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (api_error(403), "key"),
        (httpx2.ConnectError("x"), "offline"),
        (RuntimeError("x"), "unexpected"),
    ],
)
def test_errors_that_every_model_would_share_stop_at_once(error, reason):
    client, calls = make({"one": [(0, error)]})
    with pytest.raises(ModelError, match=reason):
        ask(client)
    assert calls == ["one"]


def test_the_free_limit_is_not_retried():
    client, calls = make({"one": [(0, api_error(429))], "two": [(0, api_error(429))]})
    with pytest.raises(ModelError, match="limit"):
        ask(client)
    assert calls == ["one", "two"]


def test_an_answer_in_the_wrong_shape_is_retried():
    client, _ = make({"one": [(0, "{}"), (0, GOOD)], "two": [(0, api_error(429))]})
    assert ask(client).model == "one"


def test_gives_up_when_nobody_answers():
    client, _ = make({"one": [(9, GOOD)], "two": [(9, GOOD)]})
    client.settings.timeout_s = -1.5  # gives up after half a second
    with pytest.raises(ModelError, match="timeout"):
        ask(client)
