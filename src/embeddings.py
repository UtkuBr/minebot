"""
Embedding (belge arama) katmanı: bge-m3.

Cevabı hangi yapay zeka üretirse üretsin (Ollama, Groq, Claude) belge araması
bu modelle, bilgisayarın kendisinde yapılır. API anahtarı ya da Ollama gerekmez.
Model ilk çalıştırmada indirilir (yaklaşık 570 MB) ve EMBED_CACHE_DIR içinde saklanır.

Başka bir modele geçmek için: _load_model ve MODEL_NAME değiştirilir, ardından
belgeler yeniden işlenir. Farklı modellerin vektörleri birbirine uymadığı için her
model kendi koleksiyonunu kullanır (bkz. collection_name).
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

from dotenv import load_dotenv


MODEL_NAME = "bge-m3"
_HF_REPO = "Xenova/bge-m3"
_MODEL_FILE = "onnx/model_int8.onnx"
_DIMENSION = 1024
# İşlemcide gruplamak hız kazandırmıyor, bellek kullanımını ise artırıyor
_BATCH_SIZE = 1

_model = None
_load_lock = threading.Lock()


def describe() -> str:
    return MODEL_NAME


def collection_name() -> str:
    """Embedding modeline ait ChromaDB koleksiyonunun adı."""
    load_dotenv()
    base = os.getenv("CHROMA_COLLECTION_NAME") or "staj_docs"
    return f"{base}_{MODEL_NAME}"


def _load_model():
    from fastembed import TextEmbedding
    from fastembed.common.model_description import ModelSource, PoolingType

    load_dotenv()
    cache_dir = Path(os.getenv("EMBED_CACHE_DIR") or "models")
    cache_dir.mkdir(parents=True, exist_ok=True)
    TextEmbedding.add_custom_model(
        model=MODEL_NAME,
        pooling=PoolingType.CLS,
        normalization=True,
        sources=ModelSource(hf=_HF_REPO),
        dim=_DIMENSION,
        model_file=_MODEL_FILE,
    )
    return TextEmbedding(model_name=MODEL_NAME, cache_dir=str(cache_dir))


def _embed(texts: list[str]) -> list[list[float]]:
    global _model
    if not texts:
        return []
    with _load_lock:
        if _model is None:
            _model = _load_model()
    return [vector.tolist() for vector in _model.embed(texts, batch_size=_BATCH_SIZE)]


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(texts)


def embed_query(text: str) -> list[float]:
    return _embed([text.strip()])[0]


def health_check() -> None:
    """Model yüklenebiliyor mu; değilse hata fırlatır."""
    embed_query("ping")
