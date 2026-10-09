"""
LLM sağlayıcı katmanı.

Desteklenen sağlayıcılar (.env → LLM_PROVIDER):
  - groq      : Groq API (ücretsiz katman mevcut) — GROQ_API_KEY
  - anthropic : Claude API (ücretli)             — ANTHROPIC_API_KEY
  - ollama    : Tamamen yerel model (Ollama)      — OLLAMA_BASE_URL, OLLAMA_CHAT_MODEL

LLM_PROVIDER boşsa: GROQ_API_KEY doluysa groq, değilse anthropic seçilir.
"""
from __future__ import annotations

import os
from collections.abc import Iterator

from dotenv import load_dotenv


class LLMAuthError(Exception):
    """API anahtarı eksik veya geçersiz."""


class LLMConnectionError(Exception):
    """Sağlayıcıya bağlanılamadı."""


class LLMRateLimitError(Exception):
    """Kullanım limiti aşıldı."""


_DEFAULT_MODELS = {
    "groq": "llama-3.3-70b-versatile",
    "anthropic": "claude-sonnet-5-5",
    "ollama": "qwen3:8b",
}
_MODEL_ENV = {"groq": "GROQ_CHAT_MODEL", "anthropic": "ANTHROPIC_CHAT_MODEL", "ollama": "OLLAMA_CHAT_MODEL"}
_MAX_TOKENS_ENV = {"groq": "GROQ_MAX_TOKENS", "anthropic": "ANTHROPIC_MAX_TOKENS", "ollama": "OLLAMA_MAX_TOKENS"}
# Claude 5.x modellerinde düşünme her zaman açıktır ve max_tokens'tan yer;
# düşük bir sınır cevabın yarıda kesilmesine yol açar.
_DEFAULT_MAX_TOKENS = {"groq": 2048, "anthropic": 16000, "ollama": 2048}

# Claude modelleri için düşünme derinliği (output_config.effort). Sohbet/RAG için
# düşük-orta seviye yeterli; daha yüksek değerler gecikmeyi ve maliyeti artırır.
_ANTHROPIC_EFFORT = {
    "claude-opus-5-5": "medium",
    "claude-sonnet-5-5": "low",
    "claude-haiku-5-5": "low",
}
# Güvenlik sınıflandırıcısı yanlışlıkla reddederse istek sunucu tarafında
# önerilen başka bir modelle yeniden çalıştırılır (Haiku'da bu özellik yok).
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
REFUSAL_MESSAGE = "Bu soruya güvenlik nedeniyle yanıt verilemedi. Lütfen soruyu farklı ifade etmeyi deneyin."

_clients: dict = {}


def get_provider() -> str:
    load_dotenv()
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if provider in _DEFAULT_MODELS:
        return provider
    return "groq" if os.getenv("GROQ_API_KEY", "").strip() else "anthropic"


def default_model() -> str:
    provider = get_provider()
    return os.getenv(_MODEL_ENV[provider], _DEFAULT_MODELS[provider])


def default_max_tokens() -> int:
    provider = get_provider()
    return int(os.getenv(_MAX_TOKENS_ENV[provider], str(_DEFAULT_MAX_TOKENS[provider])))


def _get_client(provider: str):
    if provider in _clients:
        return _clients[provider]

    if provider == "groq":
        import groq

        api_key = os.getenv("GROQ_API_KEY", "").strip()
        if not api_key:
            raise LLMAuthError("GROQ_API_KEY tanımlı değil.")
        client = groq.Groq(api_key=api_key)
    elif provider == "ollama":
        try:
            from src.ollama_client import OllamaClient
        except ImportError:
            from ollama_client import OllamaClient

        client = OllamaClient(base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    else:
        import anthropic

        if not os.getenv("ANTHROPIC_API_KEY", "").strip():
            raise LLMAuthError("ANTHROPIC_API_KEY tanımlı değil.")
        client = anthropic.Anthropic()

    _clients[provider] = client
    return client


def _translate_errors(provider: str, exc: Exception) -> Exception:
    """Sağlayıcıya özel hataları ortak hata sınıflarına çevirir."""
    if provider == "ollama":
        import requests

        if isinstance(exc, requests.ConnectionError):
            return LLMConnectionError(str(exc))
        return exc
    if provider == "groq":
        import groq as sdk
    else:
        import anthropic as sdk

    if isinstance(exc, (sdk.AuthenticationError, sdk.PermissionDeniedError)):
        return LLMAuthError(str(exc))
    if isinstance(exc, sdk.RateLimitError):
        return LLMRateLimitError(str(exc))
    if isinstance(exc, sdk.APIConnectionError):
        return LLMConnectionError(str(exc))
    return exc


def _groq_extra_args(model: str) -> dict:
    # Düşünen (reasoning) modellerin iç düşünce metni cevaba karışmasın
    if model.startswith("openai/gpt-oss"):
        return {"include_reasoning": False, "reasoning_effort": "low"}
    if model.startswith("qwen/"):
        return {"reasoning_format": "hidden"}
    return {}


def _anthropic_args(model: str, system: str, messages: list[dict], max_tokens: int) -> dict:
    args: dict = {
        "model": model,
        "system": system,
        "messages": messages,
        "max_tokens": max_tokens,
        "output_config": {"effort": os.getenv("ANTHROPIC_EFFORT") or _ANTHROPIC_EFFORT.get(model, "medium")},
    }
    if model in _FALLBACK_MODELS:
        args["betas"] = [_FALLBACK_BETA]
        args["fallbacks"] = "default"
    return args


def complete(model: str, system: str, messages: list[dict], max_tokens: int) -> str:
    provider = get_provider()
    if provider == "ollama":
        return "".join(stream(model, system, messages, max_tokens))
    try:
        client = _get_client(provider)
        if provider == "groq":
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system}, *messages],
                max_completion_tokens=max_tokens,
                temperature=0.2,
                **_groq_extra_args(model),
            )
            return response.choices[0].message.content or ""

        response = client.beta.messages.create(**_anthropic_args(model, system, messages, max_tokens))
        if response.stop_reason == "refusal":
            return REFUSAL_MESSAGE
        for block in response.content:
            if block.type == "text":
                return block.text
        return ""
    except (LLMAuthError, LLMConnectionError, LLMRateLimitError):
        raise
    except Exception as exc:
        raise _translate_errors(provider, exc) from exc


def stream(model: str, system: str, messages: list[dict], max_tokens: int) -> Iterator[str]:
    """Token token metin üreten generator."""
    provider = get_provider()
    try:
        client = _get_client(provider)
        if provider == "groq":
            chunks = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system}, *messages],
                max_completion_tokens=max_tokens,
                temperature=0.2,
                stream=True,
                **_groq_extra_args(model),
            )
            for chunk in chunks:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
            return

        if provider == "ollama":
            yield from client.chat_stream(
                model=model,
                messages=[{"role": "system", "content": system}, *messages],
                max_tokens=max_tokens,
            )
            return

        with client.beta.messages.stream(**_anthropic_args(model, system, messages, max_tokens)) as response:
            yield from response.text_stream
            if response.get_final_message().stop_reason == "refusal":
                yield "\n\n" + REFUSAL_MESSAGE
    except (LLMAuthError, LLMConnectionError, LLMRateLimitError):
        raise
    except Exception as exc:
        raise _translate_errors(provider, exc) from exc
