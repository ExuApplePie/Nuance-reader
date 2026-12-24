"""Builds the engine and its parts once, and shares them between pages."""

from dataclasses import dataclass

import streamlit as st

from app import demo
from engine.engine import Engine
from parts.config import ROOT, Settings, load_settings
from parts.database import Database
from parts.llm import FakeClient, GeminiClient
from parts.phrase_list import PhraseList
from parts.store import Store
from parts.trace import set_up_logging


@dataclass(frozen=True)
class App:
    engine: Engine
    phrases: PhraseList
    store: Store
    settings: Settings
    demo: bool


@st.cache_resource
def get_app() -> App:
    settings = load_settings()
    set_up_logging(ROOT / "logs")
    database = Database(ROOT / "data" / "nuance.db", ROOT / "migrations")
    phrases = PhraseList(database, ROOT / "data" / "phrases.csv", settings.phrases.max_hints)
    store = Store(database, ROOT / "data" / "cards", settings.person)
    is_demo = not settings.gemini_api_key
    if is_demo:
        fake = FakeClient(demo.reply)
        engine = Engine(phrases, store, public_client=fake, private_client=fake)
    else:
        # private_client stays empty until stage 5, so private text cannot be sent anywhere.
        gemini = GeminiClient(settings.gemini_api_key, settings.gemini)
        engine = Engine(phrases, store, public_client=gemini)
    return App(engine, phrases, store, settings, is_demo)
