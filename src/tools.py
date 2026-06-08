from __future__ import annotations

import argparse
import re

try:
    from src.chatbot import FALLBACK_ANSWER, generate_answer
    from src.phase_router import detect_phase_from_query
    from src.retriever import RetrievedChunk, search
except ImportError:
    from chatbot import FALLBACK_ANSWER, generate_answer
    from phase_router import detect_phase_from_query
    from retriever import RetrievedChunk, search


DEADLINE_KEYWORDS = [
    "son teslim",
    "teslim tarihi",
    "deadline",
    "son gün",
    "son gun",
    "en geç",
    "en gec",
    "başvuru tarihi",
    "basvuru tarihi",
    "teslim edilmelidir",
    "teslim edilir",
    "en geç teslim",
    "en gec teslim",
]

MONTH_NAMES = [
    "ocak", "şubat", "subat", "mart", "nisan", "mayıs", "mayis", "haziran",
    "temmuz", "ağustos", "agustos", "eylül", "eylul", "ekim", "kasım", "kasim", "aralık", "aralik"
]


def format_sources(sources: list[dict]) -> str:
    if not sources:
        return "Kaynak bulunamadı."

    lines = []
    for index, source in enumerate(sources, start=1):
        lines.append(
            f"[{index}] {source['source_file']} | Sayfa: {source['page_number']} | Faz: {source['phase']}"
        )

    return "\n".join(lines)


def infer_phase_if_needed(query: str, phase: str | None) -> str | None:
    if phase:
        return phase
    return detect_phase_from_query(query)


def generate_application_checklist(query: str) -> dict:
    tool_query = (
        "Yüklenen belgelere göre öğrencinin yapması gerekenleri kısa ve uygulanabilir "
        "bir başvuru kontrol listesi halinde çıkar. Belgede geçmeyen madde ekleme.\n\n"
        f"Kullanıcı isteği: {query}"
    )

    response = generate_answer(
        user_query=tool_query,
        phase="basvuru",
        top_k=6,
    )

    return {
        "tool": "checklist",
        "answer": response["answer"],
        "sources": response["sources"],
    }


def generate_report_draft(query: str) -> dict:
    tool_query = (
        "Yüklenen belgelere göre öğrencinin doldurabileceği sade bir staj raporu taslağı oluştur. "
        "Bölüm başlıklarını ver. Bilinmeyen alanlara [Doldurulacak] yaz. "
        "Belgede geçmeyen bilgi ekleme.\n\n"
        f"Kullanıcı isteği: {query}"
    )

    response = generate_answer(
        user_query=tool_query,
        phase="rapor",
        top_k=6,
    )

    return {
        "tool": "report_draft",
        "answer": response["answer"],
        "sources": response["sources"],
    }


def split_into_candidate_sentences(text: str) -> list[str]:
    raw_parts = re.split(r"[\n\.!?]+", text)
    return [part.strip() for part in raw_parts if part.strip()]


def extract_dates_from_sentence(sentence: str) -> list[str]:
    patterns = [
        r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b",          # 12.05.2026 / 12-05-2026
        r"\b\d{1,2}\s+(?:" + "|".join(MONTH_NAMES) + r")\s+\d{2,4}\b",  # 12 Mayıs 2026
        r"\b\d+\s+iş günü\b",
        r"\b\d+\s+is günü\b",
        r"\b\d+\s+gün\b",
        r"\b\d+\s+gun\b",
        r"\b\d+\s+hafta\b",
        r"\b\d+\s+ay\b",
    ]

    matches: list[str] = []

    lowered = sentence.lower()
    for pattern in patterns:
        found = re.findall(pattern, lowered, flags=re.IGNORECASE)
        matches.extend(found)

    # Tekilleştir
    unique = []
    for item in matches:
        if item not in unique:
            unique.append(item)

    return unique


def extract_deadlines_from_documents(query: str, phase: str | None = None) -> dict:
    resolved_phase = infer_phase_if_needed(query, phase)

    retrieved_chunks = search(
        query=query,
        phase=resolved_phase,
        top_k=8,
    )

    if not retrieved_chunks:
        return {
            "tool": "deadlines",
            "answer": FALLBACK_ANSWER,
            "sources": [],
        }

    found_items: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    for chunk in retrieved_chunks:
        source_file = str(chunk.metadata.get("source_file", "Bilinmiyor"))
        page_number = str(chunk.metadata.get("page_number", "Bilinmiyor"))
        phase_name = str(chunk.metadata.get("phase", "Bilinmiyor"))

        sentences = split_into_candidate_sentences(chunk.document)

        for sentence in sentences:
            lowered = sentence.lower()

            if not any(keyword in lowered for keyword in DEADLINE_KEYWORDS):
                continue

            extracted_dates = extract_dates_from_sentence(sentence)

            if not extracted_dates:
                # Tarih regex ile yakalanmasa bile deadline cümlesini sakla
                extracted_dates = ["Belgede geçen göreli/yorum gerektiren zaman ifadesi"]

            for date_text in extracted_dates:
                key = (source_file, page_number, sentence)
                if key in seen:
                    continue

                seen.add(key)
                found_items.append(
                    {
                        "date_or_period": date_text,
                        "sentence": sentence.strip(),
                        "source_file": source_file,
                        "page_number": page_number,
                        "phase": phase_name,
                    }
                )

    if not found_items:
        unique_sources = []
        seen_sources = set()
        for chunk in retrieved_chunks:
            source_key = (
                str(chunk.metadata.get("source_file", "Bilinmiyor")),
                str(chunk.metadata.get("page_number", "Bilinmiyor")),
                str(chunk.metadata.get("phase", "Bilinmiyor")),
            )
            if source_key in seen_sources:
                continue
            seen_sources.add(source_key)
            unique_sources.append(
                {
                    "source_file": source_key[0],
                    "page_number": source_key[1],
                    "phase": source_key[2],
                }
            )

        return {
            "tool": "deadlines",
            "answer": "İlgili chunk'larda açık bir tarih/deadline ifadesi yakalayamadım.",
            "sources": unique_sources,
        }

    answer_lines = ["Bulduğum tarih/deadline ifadeleri:"]
    unique_sources = []
    seen_sources = set()

    for index, item in enumerate(found_items, start=1):
        answer_lines.append(
            f"{index}. {item['date_or_period']} — {item['sentence']}"
        )

        source_key = (item["source_file"], item["page_number"], item["phase"])
        if source_key not in seen_sources:
            seen_sources.add(source_key)
            unique_sources.append(
                {
                    "source_file": item["source_file"],
                    "page_number": item["page_number"],
                    "phase": item["phase"],
                }
            )

    return {
        "tool": "deadlines",
        "answer": "\n".join(answer_lines),
        "sources": unique_sources,
    }


def run_tool(tool_name: str, query: str, phase: str | None = None) -> dict:
    if tool_name == "checklist":
        return generate_application_checklist(query)

    if tool_name == "report_draft":
        return generate_report_draft(query)

    if tool_name == "deadlines":
        return extract_deadlines_from_documents(query, phase=phase)

    raise ValueError(f"Desteklenmeyen tool: {tool_name}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Project tools")
    parser.add_argument(
        "--tool",
        required=True,
        choices=["checklist", "report_draft", "deadlines"],
        help="Çalıştırılacak araç",
    )
    parser.add_argument(
        "--query",
        required=True,
        help="Kullanıcı sorgusu",
    )
    parser.add_argument(
        "--phase",
        default=None,
        choices=["basvuru", "staj_sureci", "rapor"],
        help="İsteğe bağlı faz filtresi",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    result = run_tool(
        tool_name=args.tool,
        query=args.query,
        phase=args.phase,
    )

    print("========== TOOL RESULT ==========")
    print(f"Tool: {result['tool']}")
    print("")
    print(result["answer"])
    print("")
    print("======= KAYNAKLAR =======")
    print(format_sources(result["sources"]))
    print("=================================")


if __name__ == "__main__":
    main()