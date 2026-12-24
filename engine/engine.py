"""The core of the app. The web page and the test runner both call this, and nothing else.

A request goes in and a result comes out. The engine never imports the app, and the parts it
uses can be swapped without changing it.
"""

import re
import sqlite3
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from engine import checks, prompts
from engine.models import (
    Comparison,
    Draft,
    DraftCheck,
    DraftResult,
    Landing,
    Phrase,
    Reading,
    ReadRequest,
    ReadResult,
)
from parts.llm import Answer, LLMClient, ModelError
from parts.phrase_list import PhraseEntry, PhraseList, new_id
from parts.store import Store
from parts.trace import Trace

T = TypeVar("T", bound=BaseModel)
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


class Engine:
    def __init__(
        self,
        phrases: PhraseList,
        store: Store,
        public_client: LLMClient,
        private_client: LLMClient | None = None,
    ):
        """public_client may be a free service. Private text only ever goes to private_client."""
        self.phrases = phrases
        self.store = store
        self.public_client = public_client
        self.private_client = private_client

    def read(self, request: ReadRequest) -> ReadResult:
        """Explain a line."""
        trace = Trace()
        result = ReadResult(request=request)
        if request.remember:
            result.lookup_id = self._start("read", request, trace, prompts.version("read"))
        try:
            with trace.span("phrase_list"):
                result.matches = self.phrases.find(request.text)
            client = self.private_client if request.private else self.public_client
            answer = self._ask(
                client,
                prompts.read_prompt(request, result.matches),
                Reading,
                lambda reading: checks.check_reading(reading, request.text),
                trace,
            )
            result.reading, result.model = answer.value, answer.model
            if request.remember and not request.private:
                result.new_phrases = self._save_new_phrases(answer.value.phrases, trace)
        except ModelError as error:
            result.failure = error.reason
        self._finish(result.lookup_id, result.reading, result.failure, result.model, trace)
        return result

    def check_draft(self, draft: Draft) -> DraftResult:
        """Say how a message will land. The first call never sees what the writer meant."""
        trace = Trace()
        result = DraftResult(draft=draft)
        model = ""
        if draft.remember:
            version = prompts.version("send_landing", "send_compare")
            result.lookup_id = self._start("send", draft, trace, version)
        try:
            card = self.store.card(draft.recipient_id)
            if card is None:
                raise ModelError("no_card")
            landing = self._ask(
                self.private_client,
                prompts.landing_prompt(draft, card),
                Landing,
                lambda value: checks.check_landing(value, draft.text),
                trace,
            )
            comparison = self._ask(
                self.private_client,
                prompts.compare_prompt(draft, landing.value.landing),
                Comparison,
                checks.check_comparison,
                trace,
            )
            model = comparison.model
            values = comparison.value.model_dump()
            if comparison.value.gap == "none":
                values["rewrites"] = []
            result.check = DraftCheck(**landing.value.model_dump(), **values)
        except ModelError as error:
            result.failure = error.reason
        self._finish(result.lookup_id, result.check, result.failure, model, trace)
        return result

    # Steps shared by both

    def _ask(
        self,
        client: LLMClient | None,
        prompt: str,
        schema: type[T],
        check: Callable[[T], str | None],
        trace: Trace,
    ) -> Answer[T]:
        """Ask, check the answer, and ask once more if it was wrong."""
        if client is None:
            raise ModelError("not_connected")
        answer = client.ask(prompt, schema, trace.on_model_event)
        problem = check(answer.value)
        if problem is None:
            return answer
        trace.event("check_failed", model=answer.model, attempt=1)
        again = f"{prompt}\n\nYour last answer was rejected. {problem}"
        answer = client.ask(again, schema, trace.on_model_event)
        if check(answer.value) is None:
            return answer
        trace.event("check_failed", model=answer.model, attempt=2)
        raise ModelError("bad_answer")

    def _save_new_phrases(self, phrases: list[Phrase], trace: Trace) -> list[PhraseEntry]:
        entries = [
            PhraseEntry(
                id=new_id(),
                text=phrase.surface,
                standard_form=phrase.standard_form,
                meaning=phrase.meaning,
                language="ja" if JAPANESE.search(phrase.surface) else "en",
            )
            for phrase in phrases
            if phrase.reusable
        ]
        try:
            added = self.phrases.add_new(entries)
        except (OSError, sqlite3.Error) as error:
            trace.warn("phrases_not_saved", error=type(error).__name__)
            return []
        for _ in added:
            trace.event("phrase_added")
        return added

    def _start(self, mode: str, request: BaseModel, trace: Trace, version: str) -> str:
        """Save the input first, so it is not lost if the app closes."""
        try:
            return self.store.start_lookup(mode, request.model_dump_json(), trace.id, version)
        except sqlite3.Error as error:
            trace.warn("lookup_not_saved", error=type(error).__name__)
            return ""

    def _finish(
        self, lookup_id: str, value: BaseModel | None, failure: str, model: str, trace: Trace
    ) -> None:
        """A problem with saving must never hide an answer we already have."""
        if failure:
            trace.warn("lookup_failed", reason=failure, seconds=round(trace.seconds, 1))
        if not lookup_id:
            return
        trace.event("lookup_finished", seconds=trace.seconds, result=failure or "ok", model=model)
        result_json = value.model_dump_json() if value else ""
        for attempt in (1, 2):
            try:
                self.store.finish_lookup(lookup_id, result_json, failure, model, trace.seconds)
                self.store.save_events(trace.events)
                return
            except sqlite3.Error as error:
                trace.warn("lookup_not_saved", error=type(error).__name__, attempt=attempt)
