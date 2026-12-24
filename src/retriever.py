from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path

import chromadb
import chromadb.errors
from dotenv import load_dotenv

try:
    from src import embeddings
except ImportError:
    import embeddings


VALID_PHASES = {"basvuru", "staj_sureci", "rapor"}


@dataclass
class RetrievedChunk:
    rank: int
    document: str
    metadata: dict
    distance: float


_settings_cache: dict | None = None


def load_settings() -> dict:
    global _settings_cache
    if _settings_cache is not None:
        return _settings_cache

    load_dotenv()

    _settings_cache = {
        "collection_name": embeddings.collection_name(),
        "vector_db_dir": Path(os.getenv("VECTOR_DB_DIR", "vectordb")),
        "default_top_k": int(os.getenv("DEFAULT_TOP_K", "5")),
        # Cosine similarity eşiği: bu değerin altındaki chunk'lar filtrelenir.
        # 0.0 = filtre kapalı, önerilen başlangıç değeri: 0.3
        "cosine_threshold": float(os.getenv("COSINE_THRESHOLD", "0.0")),
    }
    return _settings_cache


def validate_phase(phase: str | None) -> str | None:
    if phase is None:
        return None

    if phase not in VALID_PHASES:
        raise ValueError(
            f"Geçersiz phase: {phase}. "
            f"Kullanılabilir değerler: {', '.join(sorted(VALID_PHASES))}"
        )

    return phase


_chroma_client: chromadb.PersistentClient | None = None
_collection_cache: dict = {}


def _get_chroma_client(vector_db_dir: Path) -> chromadb.PersistentClient:
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.PersistentClient(path=str(vector_db_dir))
    return _chroma_client


def load_collection(vector_db_dir: Path, collection_name: str):
    cache_key = f"{vector_db_dir}:{collection_name}"
    if cache_key not in _collection_cache:
        client = _get_chroma_client(vector_db_dir)
        try:
            _collection_cache[cache_key] = client.get_collection(name=collection_name)
        except chromadb.errors.NotFoundError as exc:
            raise FileNotFoundError(f"'{collection_name}' indeksi yok. Önce ingest çalıştırılmalı.") from exc
    return _collection_cache[cache_key]


def build_where_filter(phase: str | None) -> dict | None:
    phase = validate_phase(phase)

    if phase is None:
        return None

    return {"phase": phase}


def query_collection(
    collection,
    query_embedding: list[float],
    top_k: int,
    where_filter: dict | None = None,
) -> list[RetrievedChunk]:
    raw_results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    documents = raw_results.get("documents", [[]])[0]
    metadatas = raw_results.get("metadatas", [[]])[0]
    distances = raw_results.get("distances", [[]])[0]

    results: list[RetrievedChunk] = []

    for index, (document, metadata, distance) in enumerate(
        zip(documents, metadatas, distances),
        start=1,
    ):
        results.append(
            RetrievedChunk(
                rank=index,
                document=document,
                metadata=metadata or {},
                distance=float(distance),
            )
        )

    return results


def format_results(results: list[RetrievedChunk]) -> str:
    if not results:
        return "Sonuç bulunamadı."

    lines: list[str] = []

    for item in results:
        source_file = item.metadata.get("source_file", "Bilinmiyor")
        page_number = item.metadata.get("page_number", "Bilinmiyor")
        phase = item.metadata.get("phase", "Bilinmiyor")
        source_path = item.metadata.get("source_path", "-")

        preview = item.document.strip().replace("\n", " ")
        if len(preview) > 450:
            preview = preview[:450].rstrip() + "..."

        lines.append(
            "\n".join(
                [
                    f"[{item.rank}]",
                    f"distance: {item.distance:.4f}",
                    f"kaynak: {source_file}",
                    f"sayfa: {page_number}",
                    f"faz: {phase}",
                    f"yol: {source_path}",
                    f"metin: {preview}",
                    "-" * 60,
                ]
            )
        )

    return "\n".join(lines)


def distance_to_similarity(distance: float) -> float:
    """ChromaDB L2 distance → cosine similarity (normalize vektörler için)."""
    return max(0.0, min(1.0, 1.0 - distance / 2.0))


def search(
    query: str,
    phase: str | None = None,
    top_k: int | None = None,
    cosine_threshold: float | None = None,
) -> list[RetrievedChunk]:
    """
    Semantic arama yapıp chunk'ları döndürür.
    cosine_threshold > 0 ise bu eşiğin altındaki chunk'lar filtrelenir.
    """
    settings = load_settings()

    if top_k is None:
        top_k = settings["default_top_k"]
    if top_k < 1:
        raise ValueError("top_k en az 1 olmalıdır.")
    if cosine_threshold is None:
        cosine_threshold = settings["cosine_threshold"]

    vector_db_dir: Path = settings["vector_db_dir"]
    collection_name: str = settings["collection_name"]

    if not vector_db_dir.exists():
        raise FileNotFoundError(
            f"Vector DB klasörü bulunamadı: {vector_db_dir}. "
            f"Önce ingest çalıştırılmış olmalı."
        )

    collection = load_collection(vector_db_dir, collection_name)

    query_embedding = embeddings.embed_query(query)
    where_filter = build_where_filter(phase)

    chunks = query_collection(
        collection=collection,
        query_embedding=query_embedding,
        top_k=top_k,
        where_filter=where_filter,
    )

    # Cosine similarity threshold filtresi
    if cosine_threshold > 0.0:
        chunks = [
            c for c in chunks
            if distance_to_similarity(c.distance) >= cosine_threshold
        ]

    return chunks


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Semantic retriever")

    parser.add_argument(
        "--query",
        required=True,
        help="Kullanıcı sorgusu",
    )
    parser.add_argument(
        "--phase",
        choices=sorted(list(VALID_PHASES)),
        default=None,
        help="İsteğe bağlı faz filtresi",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Döndürülecek sonuç sayısı",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    results = search(
        query=args.query,
        phase=args.phase,
        top_k=args.top_k,
    )

    print("\n========== RETRIEVAL SONUCU ==========")
    print(format_results(results))
    print("======================================\n")


if __name__ == "__main__":
    main()