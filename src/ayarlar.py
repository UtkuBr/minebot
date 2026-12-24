"""Arayüzden yapılan model ve API anahtarı seçimini doğrular ve .env dosyasına yazar."""
from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv, set_key

from src import chatbot, hazirla, llm_client


ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
KEY_ENV = {"groq": "GROQ_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def is_configured() -> bool:
    """Bir sağlayıcı seçilmiş ve gerekiyorsa anahtarı girilmiş mi?"""
    load_dotenv(ENV_PATH)
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if provider == "ollama":
        return True
    return provider in KEY_ENV and bool(os.getenv(KEY_ENV[provider], "").strip())


def _write(values: dict[str, str]) -> None:
    ENV_PATH.touch(exist_ok=True)
    for name, value in values.items():
        set_key(str(ENV_PATH), name, value, quote_mode="never", encoding="utf-8")
        os.environ[name] = value
    llm_client.reset()
    chatbot.reset_settings()


def save_api(provider: str, api_key: str) -> None:
    """Anahtarı sağlayıcıda dener, geçerliyse kaydeder. Geçersizse LLMAuthError fırlatır."""
    api_key = api_key.strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,}", api_key):
        raise llm_client.LLMAuthError("Anahtar biçimi geçersiz.")
    llm_client.check_key(provider, api_key)
    _write({"LLM_PROVIDER": provider, KEY_ENV[provider]: api_key})


def save_ollama(model: str) -> None:
    """Yerel modeli gerekirse indirir ve seçer."""
    model = model.strip()
    if not re.fullmatch(r"[A-Za-z0-9._:/\-]+", model):
        raise llm_client.LLMModelMissingError(model)
    hazirla.ensure_ollama_model(model)
    _write({"LLM_PROVIDER": "ollama", "OLLAMA_CHAT_MODEL": model})
