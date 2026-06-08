from __future__ import annotations

import argparse
import math
import os
import re
from dataclasses import dataclass
from hashlib import sha1
from pathlib import Path
from typing import Iterable

import chromadb
import openpyxl
import pdfplumber
import requests
from dotenv import load_dotenv

try:
    from src.ollama_client import OllamaClient
except ImportError:
    from ollama_client import OllamaClient


VALID_PHASES = {"basvuru", "staj_sureci", "rapor"}


@dataclass
class ChunkRecord:
    chunk_id: str
    document: str
    metadata: dict


def load_settings() -> dict:
    load_dotenv()

    return {
        "collection_name": os.getenv("CHROMA_COLLECTION_NAME", "staj_docs"),
        "vector_db_dir": Path(os.getenv("VECTOR_DB_DIR", "vectordb")),
        "data_dir": Path(os.getenv("DATA_DIR", "data")),
        "chunk_size_tokens": int(os.getenv("CHUNK_SIZE_TOKENS", "350")),
        "chunk_overlap_ratio": float(os.getenv("CHUNK_OVERLAP_RATIO", "0.20")),
        "ollama_base_url": os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
        "ollama_embed_model": os.getenv("OLLAMA_EMBED_MODEL", "bge-m3"),
        "ollama_timeout_seconds": int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "180")),
        "ollama_keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "10m"),
    }


def normalize_text(text: str) -> str:
    if not text:
        return ""

    text = text.replace("\x00", " ")
    text = text.replace("\r", "\n")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def infer_phase_from_path(pdf_path: Path) -> str:
    path_parts_lower = [part.lower() for part in pdf_path.parts]

    for phase in VALID_PHASES:
        if phase in path_parts_lower:
            return phase

    filename_lower = pdf_path.name.lower()
    for phase in VALID_PHASES:
        if filename_lower.startswith(f"{phase}__"):
            return phase

    raise ValueError(
        f"'{pdf_path}' için faz tespit edilemedi. "
        f"PDF'yi data/basvuru, data/staj_sureci veya data/rapor içine taşı."
    )


def extract_page_texts(pdf_path: Path) -> list[tuple[int, str]]:
    page_texts: list[tuple[int, str]] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            raw_text = page.extract_text() or ""
            cleaned = normalize_text(raw_text)

            if not cleaned:
                continue

            page_texts.append((page_number, cleaned))

    return page_texts


def approximate_token_cost_of_word(word: str) -> int:
    return max(1, math.ceil(len(word) / 4))


def approximate_token_count(text: str) -> int:
    return sum(approximate_token_cost_of_word(word) for word in text.split())


def split_into_sentences(text: str) -> list[str]:
    """Metni cümlelere ayırır. Nokta, soru/ünlem işareti ve satır sonlarını kullanır."""
    # Cümle sonu kalıplarını kullanarak böl
    raw = re.split(r'(?<=[.!?])\s+|(?<=\n)\s*', text)
    sentences: list[str] = []
    for part in raw:
        stripped = part.strip()
        if stripped:
            sentences.append(stripped)
    return sentences


def split_text_into_chunks(
    text: str,
    target_tokens: int = 350,
    overlap_ratio: float = 0.20,
) -> list[str]:
    """
    Metni cümle sınırlarına duyarlı olarak chunk'lara ayırır.
    Önce cümlelere böler, sonra cümleleri token limitine kadar birleştirir.
    Overlap, önceki chunk'ın son cümlelerinden sağlanır.
    """
    sentences = split_into_sentences(text)
    if not sentences:
        return []

    overlap_tokens = max(1, int(target_tokens * overlap_ratio))
    chunks: list[str] = []

    current_sentences: list[str] = []
    current_tokens = 0

    for sentence in sentences:
        sentence_tokens = approximate_token_count(sentence)

        # Tek bir cümle hedef token sayısını aşıyorsa kelime bazlı böl
        if sentence_tokens > target_tokens:
            # Önce mevcut birikimi kaydet
            if current_sentences:
                chunks.append(" ".join(current_sentences))
                current_sentences = []
                current_tokens = 0

            # Uzun cümleyi kelime bazlı böl (fallback)
            sub_chunks = _split_long_sentence(sentence, target_tokens, overlap_ratio)
            chunks.extend(sub_chunks)
            continue

        # Yeni cümle eklenince limit aşılacak mı?
        if current_tokens + sentence_tokens > target_tokens and current_sentences:
            chunks.append(" ".join(current_sentences))

            # Overlap: son cümleleri taşı
            overlap_sentences: list[str] = []
            overlap_count = 0
            for prev in reversed(current_sentences):
                prev_tokens = approximate_token_count(prev)
                if overlap_count + prev_tokens > overlap_tokens:
                    break
                overlap_sentences.insert(0, prev)
                overlap_count += prev_tokens

            current_sentences = overlap_sentences
            current_tokens = overlap_count

        current_sentences.append(sentence)
        current_tokens += sentence_tokens

    # Kalan cümleleri son chunk olarak ekle
    if current_sentences:
        remaining = " ".join(current_sentences)
        # Çok kısa kalıyorsa önceki chunk ile birleştir
        if (
            chunks
            and approximate_token_count(remaining) < max(50, int(target_tokens * 0.20))
        ):
            chunks[-1] = f"{chunks[-1]} {remaining}".strip()
        else:
            chunks.append(remaining)

    return chunks


def _split_long_sentence(
    sentence: str,
    target_tokens: int,
    overlap_ratio: float,
) -> list[str]:
    """Tek bir uzun cümleyi kelime bazlı böler (fallback)."""
    words = sentence.split()
    if not words:
        return []

    overlap_tokens = max(1, int(target_tokens * overlap_ratio))
    sub_chunks: list[str] = []
    start = 0

    while start < len(words):
        current_tokens = 0
        end = start

        while end < len(words):
            cost = approximate_token_cost_of_word(words[end])
            if end > start and current_tokens + cost > target_tokens:
                break
            current_tokens += cost
            end += 1

        chunk_text = " ".join(words[start:end]).strip()
        if chunk_text:
            sub_chunks.append(chunk_text)

        if end >= len(words):
            break

        # Overlap
        backtrack_tokens = 0
        new_start = end
        while new_start > start and backtrack_tokens < overlap_tokens:
            new_start -= 1
            backtrack_tokens += approximate_token_cost_of_word(words[new_start])
        if new_start == start:
            new_start = end

        start = new_start

    return sub_chunks


def build_chunk_id(source_path: str, page_number: int, chunk_index: int, text: str) -> str:
    digest = sha1(text.encode("utf-8")).hexdigest()[:12]
    safe_source = source_path.replace("/", "__").replace("\\", "__")
    return f"{safe_source}__p{page_number}__c{chunk_index}__{digest}"


def detect_language(text: str) -> str:
    """Basit dil tespiti: Türkçe karakterlerin yoğunluğuna göre karar verir."""
    turkish_chars = set("ğüşıöçĞÜŞİÖÇ")
    turkish_count = sum(1 for c in text if c in turkish_chars)
    # Türkçe karakter oranı %0.5'ten fazlaysa Türkçe kabul et
    ratio = turkish_count / max(len(text), 1)
    return "tr" if ratio > 0.005 else "en"


def build_doc_header(source_file: str, page_number: int, phase: str) -> str:
    """
    Her chunk'a eklenen kısa başlık.
    Embedding modeline belgenin neyle ilgili olduğunu söyler → MRR artar.
    """
    stem = Path(source_file).stem.replace("_", " ").replace("-", " ").title()
    phase_label = {
        "basvuru": "Başvuru",
        "staj_sureci": "Staj Süreci",
        "rapor": "Rapor",
    }.get(phase, phase.title())
    return f"[Kaynak: {stem} | Sayfa {page_number} | {phase_label}]"


def build_records_for_pdf(
    pdf_path: Path,
    data_dir: Path,
    target_tokens: int,
    overlap_ratio: float,
) -> list[ChunkRecord]:
    phase = infer_phase_from_path(pdf_path)
    source_file = pdf_path.name
    source_path = str(pdf_path.relative_to(data_dir)).replace("\\", "/")

    page_texts = extract_page_texts(pdf_path)
    records: list[ChunkRecord] = []

    for page_number, page_text in page_texts:
        chunks = split_text_into_chunks(
            text=page_text,
            target_tokens=target_tokens,
            overlap_ratio=overlap_ratio,
        )

        # Her chunk'a belge başlığı ekle → embedding kalitesi artar
        header = build_doc_header(source_file, page_number, phase)

        for chunk_index, chunk_text in enumerate(chunks):
            enriched_text = f"{header}\n{chunk_text}"

            metadata = {
                "source_file": source_file,
                "source_path": source_path,
                "page_number": page_number,
                "phase": phase,
                "chunk_index": chunk_index,
                "language": detect_language(chunk_text),
            }

            chunk_id = build_chunk_id(
                source_path=source_path,
                page_number=page_number,
                chunk_index=chunk_index,
                text=chunk_text,
            )

            records.append(
                ChunkRecord(
                    chunk_id=chunk_id,
                    document=enriched_text,
                    metadata=metadata,
                )
            )

    return records


def iter_pdf_paths(data_dir: Path, phase_filter: str | None = None) -> Iterable[Path]:
    if phase_filter:
        phase_dir = data_dir / phase_filter
        if not phase_dir.exists():
            raise FileNotFoundError(f"Faz klasörü bulunamadı: {phase_dir}")
        yield from sorted(phase_dir.rglob("*.pdf"))
        return

    yield from sorted(data_dir.rglob("*.pdf"))


def iter_excel_paths(data_dir: Path, phase_filter: str | None = None) -> Iterable[Path]:
    if phase_filter:
        phase_dir = data_dir / phase_filter
        if not phase_dir.exists():
            raise FileNotFoundError(f"Faz klasörü bulunamadı: {phase_dir}")
        yield from sorted(phase_dir.rglob("*.xlsx"))
        return

    yield from sorted(data_dir.rglob("*.xlsx"))


def read_faq_rows(excel_path: Path) -> list[tuple[str, str]]:
    """
    Excel dosyasından (soru, cevap) çiftlerini okur.
    İlk satır başlık kabul edilir; 'soru'/'cevap' içeren sütunlar bulunur,
    yoksa sırasıyla ilk iki sütun kullanılır.
    """
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb.active

    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    if len(rows) < 2:
        return []

    headers = [str(h).strip().lower() if h is not None else "" for h in rows[0]]

    soru_idx = next(
        (i for i, h in enumerate(headers) if "soru" in h or "question" in h or "q" == h),
        0,
    )
    cevap_idx = next(
        (i for i, h in enumerate(headers) if "cevap" in h or "answer" in h or "a" == h),
        1,
    )

    pairs: list[tuple[str, str]] = []
    for row in rows[1:]:
        soru = str(row[soru_idx]).strip() if soru_idx < len(row) and row[soru_idx] else ""
        cevap = str(row[cevap_idx]).strip() if cevap_idx < len(row) and row[cevap_idx] else ""
        if soru and cevap:
            pairs.append((soru, cevap))

    return pairs


def build_records_for_excel(
    excel_path: Path,
    data_dir: Path,
) -> list[ChunkRecord]:
    phase = infer_phase_from_path(excel_path)
    source_file = excel_path.name
    source_path = str(excel_path.relative_to(data_dir)).replace("\\", "/")

    faq_rows = read_faq_rows(excel_path)
    records: list[ChunkRecord] = []

    phase_label = {
        "basvuru": "Başvuru",
        "staj_sureci": "Staj Süreci",
        "rapor": "Rapor",
    }.get(phase, phase.title())

    for row_index, (soru, cevap) in enumerate(faq_rows, start=1):
        text = f"S: {soru}\nC: {cevap}"
        header = f"[Kaynak: FAQ | Satır {row_index} | {phase_label}]"
        enriched_text = f"{header}\n{text}"

        digest = sha1(text.encode("utf-8")).hexdigest()[:12]
        safe_source = source_path.replace("/", "__").replace("\\", "__")
        chunk_id = f"{safe_source}__r{row_index}__{digest}"

        metadata = {
            "source_file": source_file,
            "source_path": source_path,
            "page_number": row_index,
            "phase": phase,
            "chunk_index": 0,
            "language": detect_language(text),
            "source_type": "faq",
        }

        records.append(
            ChunkRecord(
                chunk_id=chunk_id,
                document=enriched_text,
                metadata=metadata,
            )
        )

    return records


def get_collection(client: chromadb.PersistentClient, collection_name: str):
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def delete_existing_source_records(collection, source_path: str) -> int:
    existing = collection.get(where={"source_path": source_path})
    existing_ids = existing.get("ids", [])

    if existing_ids:
        collection.delete(ids=existing_ids)

    return len(existing_ids)


def embed_documents(
    ollama_client: OllamaClient,
    model_name: str,
    documents: list[str],
    keep_alive: str,
    batch_size: int = 32,
) -> list[list[float]]:
    all_embeddings: list[list[float]] = []

    for start_index in range(0, len(documents), batch_size):
        batch_docs = documents[start_index:start_index + batch_size]
        batch_embeddings = ollama_client.embed(
            model=model_name,
            texts=batch_docs,
            keep_alive=keep_alive,
        )
        all_embeddings.extend(batch_embeddings)

    return all_embeddings


def add_records_in_batches(collection, records: list[ChunkRecord], embeddings: list[list[float]], batch_size: int = 128) -> None:
    for start_index in range(0, len(records), batch_size):
        end_index = start_index + batch_size
        batch_records = records[start_index:end_index]
        batch_embeddings = embeddings[start_index:end_index]

        collection.add(
            ids=[record.chunk_id for record in batch_records],
            documents=[record.document for record in batch_records],
            metadatas=[record.metadata for record in batch_records],
            embeddings=batch_embeddings,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PDF ingest pipeline (Ollama embeddings)")
    parser.add_argument("--reset", action="store_true", help="Collection'ı tamamen sıfırla")
    parser.add_argument(
        "--phase",
        choices=sorted(list(VALID_PHASES)),
        default=None,
        help="Sadece belirli bir fazı ingest et",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = load_settings()

    data_dir: Path = settings["data_dir"]
    vector_db_dir: Path = settings["vector_db_dir"]
    collection_name: str = settings["collection_name"]
    chunk_size_tokens: int = settings["chunk_size_tokens"]
    chunk_overlap_ratio: float = settings["chunk_overlap_ratio"]

    ollama_client = OllamaClient(
        base_url=settings["ollama_base_url"],
        timeout_seconds=settings["ollama_timeout_seconds"],
    )
    ollama_embed_model = settings["ollama_embed_model"]
    ollama_keep_alive = settings["ollama_keep_alive"]

    if not data_dir.exists():
        raise FileNotFoundError(
            f"Data klasörü bulunamadı: {data_dir}. "
            f"Önce data/basvuru, data/staj_sureci, data/rapor klasörlerini oluştur."
        )

    vector_db_dir.mkdir(parents=True, exist_ok=True)

    # Ollama erişimi erken kontrol edilsin
    ollama_client.list_models()

    pdf_paths = list(iter_pdf_paths(data_dir=data_dir, phase_filter=args.phase))
    excel_paths = list(iter_excel_paths(data_dir=data_dir, phase_filter=args.phase))

    if not pdf_paths and not excel_paths:
        print("[UYARI] Hiç PDF veya Excel dosyası bulunamadı. İşlem yapılmadı.")
        return

    print(f"[INFO] Ollama embedding modeli kullanılacak: {ollama_embed_model}")

    client = chromadb.PersistentClient(path=str(vector_db_dir))

    if args.reset:
        try:
            client.delete_collection(name=collection_name)
            print(f"[INFO] '{collection_name}' collection silindi.")
        except ValueError:
            print(f"[INFO] '{collection_name}' collection zaten yoktu; devam ediliyor.")

    collection = get_collection(client, collection_name)

    total_pdf_count = 0
    total_excel_count = 0
    total_chunk_count = 0

    for pdf_path in pdf_paths:
        try:
            phase = infer_phase_from_path(pdf_path)
            source_path = str(pdf_path.relative_to(data_dir)).replace("\\", "/")

            print(f"\n[INFO] İşleniyor: {source_path} | phase={phase}")

            records = build_records_for_pdf(
                pdf_path=pdf_path,
                data_dir=data_dir,
                target_tokens=chunk_size_tokens,
                overlap_ratio=chunk_overlap_ratio,
            )

            if not records:
                print(f"[UYARI] Metin çıkarılamadı veya boş içerik: {source_path}")
                continue

            deleted_count = delete_existing_source_records(collection, source_path=source_path)
            if deleted_count:
                print(f"[INFO] Eski kayıtlar silindi: {deleted_count}")

            documents = [record.document for record in records]
            embeddings = embed_documents(
                ollama_client=ollama_client,
                model_name=ollama_embed_model,
                documents=documents,
                keep_alive=ollama_keep_alive,
            )
            add_records_in_batches(collection, records, embeddings)

            total_pdf_count += 1
            total_chunk_count += len(records)

            print(f"[OK] {source_path} -> {len(records)} chunk yazıldı.")

        except requests.exceptions.RequestException as exc:
            print(f"[HATA] Ollama bağlantı hatası, ingest durduruluyor: {exc}")
            raise
        except Exception as exc:
            print(f"[HATA] {pdf_path}: {exc}")

    for excel_path in excel_paths:
        try:
            phase = infer_phase_from_path(excel_path)
            source_path = str(excel_path.relative_to(data_dir)).replace("\\", "/")

            print(f"\n[INFO] FAQ Excel işleniyor: {source_path} | phase={phase}")

            records = build_records_for_excel(
                excel_path=excel_path,
                data_dir=data_dir,
            )

            if not records:
                print(f"[UYARI] Satır çıkarılamadı veya boş içerik: {source_path}")
                continue

            deleted_count = delete_existing_source_records(collection, source_path=source_path)
            if deleted_count:
                print(f"[INFO] Eski kayıtlar silindi: {deleted_count}")

            documents = [record.document for record in records]
            embeddings = embed_documents(
                ollama_client=ollama_client,
                model_name=ollama_embed_model,
                documents=documents,
                keep_alive=ollama_keep_alive,
            )
            add_records_in_batches(collection, records, embeddings)

            total_excel_count += 1
            total_chunk_count += len(records)

            print(f"[OK] {source_path} -> {len(records)} FAQ chunk yazıldı.")

        except requests.exceptions.RequestException as exc:
            print(f"[HATA] Ollama bağlantı hatası, ingest durduruluyor: {exc}")
            raise
        except Exception as exc:
            print(f"[HATA] {excel_path}: {exc}")

    print("\n========== İNGEST TAMAMLANDI ==========")
    print(f"İşlenen PDF sayısı : {total_pdf_count}")
    print(f"İşlenen Excel sayısı: {total_excel_count}")
    print(f"Yazılan chunk sayısı: {total_chunk_count}")
    print(f"Collection toplam kayıt sayısı: {collection.count()}")
    print("=======================================")


if __name__ == "__main__":
    main()