"""Reads config.toml and .env."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent


class GeminiSettings(BaseModel):
    models: list[str]
    thinking: str
    minimal_thinking_models: list[str]
    next_model_after_s: float
    retry_waits_s: list[float]
    timeout_s: float


class PhraseSettings(BaseModel):
    max_hints: int


class Settings(BaseModel):
    gemini: GeminiSettings
    phrases: PhraseSettings
    gemini_api_key: str
    person: str
    language: str


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    values = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    return Settings(
        **values,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        person=os.getenv("NUANCE_PERSON", "").strip() or "local",
        language="ja" if os.getenv("NUANCE_LANGUAGE", "").strip() == "ja" else "en",
    )
