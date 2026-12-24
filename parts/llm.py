"""Talks to the AI. The engine only knows LLMClient, so the model behind it can change."""

import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar

import httpx2
from google import genai
from google.genai import errors
from pydantic import BaseModel, ValidationError

from parts.config import GeminiSettings

T = TypeVar("T", bound=BaseModel)
# Called as on_event("model_started" or "model_finished", model=..., attempt=..., ...).
# It never receives the prompt or the answer.
OnEvent = Callable[..., None]


@dataclass(frozen=True)
class Answer(Generic[T]):
    value: T
    model: str


class ModelError(Exception):
    """The AI could not answer. `reason` is a short code that the app turns into a message."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class LLMClient(Protocol):
    def ask(self, prompt: str, schema: type[T], on_event: OnEvent) -> Answer[T]: ...


@dataclass(frozen=True)
class Attempt:
    """What happened when one model was asked once."""

    model: str
    number: int
    result: str  # "answered", or the reason it failed
    seconds: float
    value: BaseModel | None = None
    thinking_tokens: int = 0
    answer_tokens: int = 0
    fatal: bool = False  # another model would fail the same way
    retry: bool = False  # the same model may work in a moment


REASONS = {400: "key", 401: "key", 403: "key", 404: "not_found", 429: "limit", 504: "timeout"}
# Another model may still work after these.
TRY_NEXT_MODEL = {404, 429, 500, 502, 503, 504}
# The same model may work a moment later after these.
RETRY_SAME_MODEL = {500, 502, 503}


class GeminiClient:
    """Asks one free model, and brings in the next if it is slow or fails.

    Google may use free-tier text to improve its products, so never send private messages here.
    """

    def __init__(self, api_key: str, settings: GeminiSettings):
        self.settings = settings
        self._models = list(settings.models)
        self._client = genai.Client(
            api_key=api_key,
            # One attempt per call: the library's own retries would multiply with ours.
            http_options={
                "timeout": int(settings.timeout_s * 1000),
                "retry_options": {"attempts": 1},
            },
        )

    def ask(self, prompt: str, schema: type[T], on_event: OnEvent) -> Answer[T]:
        results: queue.Queue[Attempt] = queue.Queue()
        to_start = list(self._models)
        tries = dict.fromkeys(to_start, 0)
        running = 0
        start = time.perf_counter()
        next_start = 0.0
        why = "first"
        last_reason = "unexpected"
        # Two extra seconds let Google's own timeout message arrive first.
        give_up_after = self.settings.timeout_s + 2

        while to_start or running:
            now = time.perf_counter() - start
            if now >= give_up_after:
                raise ModelError("timeout")
            if to_start and now >= next_start:
                model = to_start.pop(0)
                tries[model] += 1
                number = tries[model]
                on_event(
                    "model_started", model=model, attempt=number, why="retry" if number > 1 else why
                )
                # Daemon threads: a slow call we no longer need cannot keep the program open.
                threading.Thread(
                    target=lambda m=model, n=number: results.put(self._try(m, n, prompt, schema)),
                    daemon=True,
                ).start()
                running += 1
                next_start = now + self.settings.next_model_after_s
                why = "slow"
                continue

            wake_at = min(give_up_after, next_start) if to_start else give_up_after
            try:
                done = results.get(timeout=max(0.01, wake_at - now))
            except queue.Empty:
                continue

            running -= 1
            on_event(
                "model_finished",
                model=done.model,
                attempt=done.number,
                result=done.result,
                seconds=done.seconds,
                thinking_tokens=done.thinking_tokens,
                answer_tokens=done.answer_tokens,
            )
            if done.value is not None:
                # Ask the model that just worked first next time.
                self._models = sorted(self._models, key=lambda m: m != done.model)
                return Answer(done.value, done.model)
            last_reason = done.result
            if done.fatal:
                break
            if done.retry and done.number <= len(self.settings.retry_waits_s):
                to_start.append(done.model)
            if to_start:
                # Ask an unused model at once, but give a busy one a moment.
                used = tries[to_start[0]]
                wait = self.settings.retry_waits_s[used - 1] if used else 0
                next_start = time.perf_counter() - start + wait
                why = "failed"

        raise ModelError(last_reason)

    def _try(self, model: str, number: int, prompt: str, schema: type[BaseModel]) -> Attempt:
        """Ask one model once, and turn every expected failure into a reason."""
        start = time.perf_counter()

        def failed(reason: str, **flags: bool) -> Attempt:
            return Attempt(model, number, reason, time.perf_counter() - start, **flags)

        try:
            text, thinking_tokens, answer_tokens = self._call(model, prompt, schema)
            value = schema.model_validate_json(text)
        except errors.APIError as error:
            return failed(
                REASONS.get(error.code, "busy"),
                fatal=error.code not in TRY_NEXT_MODEL,
                retry=error.code in RETRY_SAME_MODEL,
            )
        except ValidationError:
            return failed("bad_answer", retry=True)
        except httpx2.TimeoutException:
            return failed("timeout")
        except httpx2.HTTPError:
            return failed("offline", fatal=True)
        except Exception:  # a crash in a thread would otherwise look like a slow model
            return failed("unexpected", fatal=True)
        seconds = time.perf_counter() - start
        return Attempt(model, number, "answered", seconds, value, thinking_tokens, answer_tokens)

    def _call(self, model: str, prompt: str, schema: type[BaseModel]) -> tuple[str, int, int]:
        thinking = self.settings.thinking
        if thinking == "minimal" and model not in self.settings.minimal_thinking_models:
            thinking = "low"
        response = self._client.models.generate_content(
            model=model,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_json_schema": schema.model_json_schema(),
                "thinking_config": {"thinking_level": thinking},
            },
        )
        usage = response.usage_metadata
        return (
            response.text or "",
            (usage and usage.thoughts_token_count) or 0,
            (usage and usage.candidates_token_count) or 0,
        )


class FakeClient:
    """Returns prepared answers, so tests and demo mode need no key and no internet.

    `reply` receives the prompt and the schema. It returns an answer or raises ModelError.
    """

    def __init__(self, reply: Callable[[str, type[BaseModel]], BaseModel]):
        self.reply = reply
        self.prompts: list[str] = []

    def ask(self, prompt: str, schema: type[T], on_event: OnEvent) -> Answer[T]:
        self.prompts.append(prompt)
        on_event("model_started", model="fake", attempt=1, why="first")
        try:
            value = self.reply(prompt, schema)
        except ModelError as error:
            on_event("model_finished", model="fake", attempt=1, result=error.reason, seconds=0.0)
            raise
        on_event("model_finished", model="fake", attempt=1, result="answered", seconds=0.0)
        return Answer(value, "fake")
