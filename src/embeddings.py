"""
Embedding sağlayıcı katmanı.

Desteklenen sağlayıcılar (.env → EMBED_PROVIDER):
  - local  : Bilgisayarda çalışan çok dilli model (fastembed / ONNX). API key gerekmez,
             model ilk çalıştırmada indirilir ve LOCAL_EMBED_CACHE_DIR içinde saklanır.
  - voyage : Voyage AI API — VOYAGE_API_KEY

EMBED_PROVIDER boşsa: VOYAGE_API_KEY doluysa voyage, değilse local seçilir.

Önemli: vektör veritabanı hangi embedding modeliyle oluşturulduysa sorgular da aynı
modelle yapılmalıdır. Sağlayıcı/model değişirse `python -m src.ingest --reset` çalıştır.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

try:
    from src.voyage_client import get_voyage_client
except ImportError:
    from voyage_client import get_voyage_client


DEFAULT_LOCAL_MODEL = "intfloat/multilingual-e5-large"

_local_model = None


def get_provider() -> str:
    load_dotenv()
    provider = os.getenv("EMBED_PROVIDER", "").strip().lower()
    if provider in {"local", "voyage"}:
        return provider
    return "voyage" if os.getenv("VOYAGE_API_KEY", "").strip() else "local"


def _local_model_name() -> str:
    return os.getenv("LOCAL_EMBED_MODEL", DEFAULT_LOCAL_MODEL)


def describe() -> str:
    if get_provider() == "voyage":
        return f"Voyage AI ({os.getenv('VOYAGE_EMBED_MODEL', 'voyage-3')})"
    return f"Yerel ({_local_model_name()})"


def _get_local_model():
    global _local_model
    if _local_model is None:
        from fastembed import TextEmbedding

        cache_dir = Path(os.getenv("LOCAL_EMBED_CACHE_DIR", "models"))
        cache_dir.mkdir(parents=True, exist_ok=True)
        _local_model = TextEmbedding(model_name=_local_model_name(), cache_dir=str(cache_dir))
    return _local_model


def _e5_prefix(input_type: str) -> str:
    # e5 ailesi modeller "query: " / "passage: " önekleriyle eğitilmiştir
    if "e5" not in _local_model_name().lower():
        return ""
    return "query: " if input_type == "query" else "passage: "


def _embed(texts: list[str], input_type: str) -> list[list[float]]:
    if not texts:
        return []

    if get_provider() == "voyage":
        client = get_voyage_client(
            api_key=os.getenv("VOYAGE_API_KEY", ""),
            timeout_seconds=int(os.getenv("VOYAGE_TIMEOUT_SECONDS", "60")),
        )
        return client.embed(
            model=os.getenv("VOYAGE_EMBED_MODEL", "voyage-3"),
            texts=texts,
            input_type=input_type,  # type: ignore[arg-type]
        )

    prefix = _e5_prefix(input_type)
    model = _get_local_model()
    return [vector.tolist() for vector in model.embed([prefix + t for t in texts])]


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(texts, "document")


def embed_query(text: str) -> list[float]:
    return _embed([text.strip()], "query")[0]


def health_check() -> None:
    """Sağlayıcı erişilebilir mi / model yüklenebiliyor mu; değilse hata fırlatır."""
    embed_query("ping")
