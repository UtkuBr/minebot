from __future__ import annotations

import argparse
import os

import anthropic
from dotenv import load_dotenv

try:
    from src.phase_router import detect_phase_from_query
    from src.retriever import RetrievedChunk, search
except ImportError:
    from phase_router import detect_phase_from_query
    from retriever import RetrievedChunk, search


FALLBACK_ANSWER = "Bu bilgiye yüklenen belgelerde ulaşamadım."

_settings_cache: dict | None = None
_anthropic_client: anthropic.Anthropic | None = None

# Geniş/yapısal sorularda top_k otomatik artar
_COMPREHENSIVE_KEYWORDS = [
    # "olmalı / olmali" varyantları
    "nasıl olmalı", "nasıl olmali", "ne olmalı", "ne olmali",
    "neler olmalı", "neler olmali", "neleri olmalı", "neleri olmali",
    # "neler / hangi" sorgu kalıpları
    "neler bulunur", "neler bulunmalı", "neler bulunmali",
    "neler yer alır", "neler yer alir", "neler yer almalı", "neler yer almali",
    "neler var", "neler içerir", "neler icerir",
    "ne yer alır", "ne yer alir", "ne içerir", "ne icerir",
    "ne kapsar", "ne kapsamalı", "ne kapsamali",
    "nelerden oluşur", "nelerden olusur", "nelerden oluşmalı", "nelerden olusmali",
    "hangi bölüm", "hangi bolum", "hangi bölümler", "hangi bolumler",
    "hangi başlık", "hangi baslik", "hangi başlıklar", "hangi basliklar",
    "hangi kısım", "hangi kisim",
    # Yapı / içindekiler vurgulu
    "bölümler", "bolumler", "alt başlık", "alt baslik", "alt başlıklar", "alt basliklar",
    "yapısı", "yapisi", "yapı", "yapi",
    "içeriği", "icerigi", "içerik", "icerik", "içindekiler", "icindekiler",
    "format", "şablon", "sablon", "taslak", "template",
    # Kapsayıcı sorgular
    "tüm", "bütün", "butun", "hepsi", "tam liste", "liste", "listele",
    # Süreç / sıralama
    "adımlar", "adimlar", "aşamalar", "asamalar", "aşama", "asama", "adım", "adim",
    "süreç", "surec", "sıra", "sira", "sıralama", "siralama",
    "kurallar", "kural", "gereklilikler", "gerekler", "gereklilik",
    # İngilizce
    "sections", "structure", "outline", "format", "how should",
    "all sections", "components", "what should", "what are", "what is included",
    "what must", "everything", "complete list", "full list",
    "requirements", "rules", "steps", "phases", "stages",
]
_COMPREHENSIVE_MIN_TOP_K = 15
_COMPREHENSIVE_MAX_TOP_K = 25


def is_comprehensive_query(query: str) -> bool:
    lower = query.lower()
    return any(kw in lower for kw in _COMPREHENSIVE_KEYWORDS)


def resolve_top_k(user_query: str, requested_top_k: int) -> int:
    if is_comprehensive_query(user_query):
        return min(_COMPREHENSIVE_MAX_TOP_K, max(requested_top_k, _COMPREHENSIVE_MIN_TOP_K))
    return requested_top_k


def load_settings() -> dict:
    global _settings_cache
    if _settings_cache is not None:
        return _settings_cache

    load_dotenv()

    _settings_cache = {
        "anthropic_chat_model": os.getenv("ANTHROPIC_CHAT_MODEL", "claude-haiku-4-5-20251001"),
        "anthropic_max_tokens": int(os.getenv("ANTHROPIC_MAX_TOKENS", "4096")),
        "max_history_messages": int(os.getenv("MAX_HISTORY_MESSAGES", "6")),
        "default_top_k": int(os.getenv("DEFAULT_TOP_K", "5")),
    }
    return _settings_cache


def get_anthropic_client() -> anthropic.Anthropic:
    global _anthropic_client
    if _anthropic_client is None:
        # Reads ANTHROPIC_API_KEY from env automatically
        _anthropic_client = anthropic.Anthropic()
    return _anthropic_client


def build_system_prompt() -> str:
    return (
        "Sen bir üniversite staj danışmanısın. "
        "Üslubun resmi ama öğrenci dostudur. "
        "Kullanıcıya yalnızca verilen belge bağlamına dayanarak cevap ver.\n\n"
        "ÇİFT DİL DESTEĞİ:\n"
        "- Belgeler Türkçe veya İngilizce olabilir. Her iki dildeki belgeleri de oku ve anla.\n"
        "- Kullanıcı hangi dilde soru soruyorsa o dilde cevap ver.\n"
        "- İngilizce belgeden alınan bilgiyi, kullanıcı Türkçe soruyorsa Türkçeye çevirerek sun.\n"
        "- Türkçe belgeden alınan bilgiyi, kullanıcı İngilizce soruyorsa İngilizceye çevirerek sun.\n\n"
        "ZORUNLU KURALLAR:\n"
        "1) Yalnızca sağlanan bağlamdaki bilgilere dayan.\n"
        "2) Bağlamda açıkça geçmeyen bilgi ekleme.\n"
        "3) Tahmin yapma, uydurma yapma, genel dış bilgi ekleme.\n"
        "4) Bağlam bu soruyu yanıtlamaya yetmiyorsa TAM OLARAK şu cümleyi yaz:\n"
        f'"{FALLBACK_ANSWER}"\n'
        "5) Kullanıcının diline göre cevap ver (Türkçe soru → Türkçe cevap, İngilizce soru → İngilizce cevap).\n"
        "6) Cevap açık ve düzenli olsun. Liste, bölüm veya alt başlık içeren sorularda "
        "bağlamdaki tüm maddeleri eksiksiz sırala; hiçbirini atlama veya kısaltma.\n"
        "7) Belgeler arasında belirsizlik veya çelişki varsa bunu açıkça belirt.\n"
    )


def trim_history(chat_history: list[dict] | None, max_messages: int) -> list[dict]:
    if not chat_history:
        return []

    filtered = [
        msg for msg in chat_history
        if msg.get("role") in {"user", "assistant"} and msg.get("content")
    ]

    return filtered[-max_messages:]


def build_context_block(retrieved_chunks: list[RetrievedChunk]) -> str:
    if not retrieved_chunks:
        return "Bağlam bulunamadı."

    blocks: list[str] = []

    for item in retrieved_chunks:
        source_file = item.metadata.get("source_file", "Bilinmiyor")
        page_number = item.metadata.get("page_number", "Bilinmiyor")
        phase = item.metadata.get("phase", "Bilinmiyor")

        blocks.append(
            "\n".join(
                [
                    f"[KAYNAK {item.rank}]",
                    f"Dosya: {source_file}",
                    f"Sayfa: {page_number}",
                    f"Faz: {phase}",
                    f"İçerik: {item.document}",
                ]
            )
        )

    return "\n\n".join(blocks)


def build_user_message(user_query: str, retrieved_chunks: list[RetrievedChunk]) -> str:
    context_block = build_context_block(retrieved_chunks)

    return (
        "Aşağıda belge bağlamı verilmiştir.\n\n"
        "BELGE BAĞLAMI:\n"
        f"{context_block}\n\n"
        "KULLANICI SORUSU:\n"
        f"{user_query}\n\n"
        "Yalnızca bu bağlama dayanarak cevap ver. "
        f"Eğer bağlam yeterli değilse şu cümleyi aynen yaz: {FALLBACK_ANSWER}"
    )


def get_unique_sources(retrieved_chunks: list[RetrievedChunk]) -> list[dict]:
    unique_items: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    for item in retrieved_chunks:
        source_file = str(item.metadata.get("source_file", "Bilinmiyor"))
        page_number = str(item.metadata.get("page_number", "Bilinmiyor"))
        phase = str(item.metadata.get("phase", "Bilinmiyor"))

        key = (source_file, page_number, phase)
        if key in seen:
            continue

        seen.add(key)
        unique_items.append(
            {
                "source_file": source_file,
                "page_number": page_number,
                "phase": phase,
            }
        )

    return unique_items


def resolve_phase(user_query: str, phase: str | None) -> str | None:
    if phase:
        return phase

    return detect_phase_from_query(user_query)


def _make_anthropic_stream(
    client: anthropic.Anthropic,
    model: str,
    system: str,
    messages: list[dict],
    max_tokens: int,
):
    """Generator that streams text tokens from the Anthropic API."""
    with client.messages.stream(
        model=model,
        system=system,
        messages=messages,
        max_tokens=max_tokens,
    ) as stream:
        for text in stream.text_stream:
            yield text


def generate_answer(
    user_query: str,
    phase: str | None = None,
    chat_history: list[dict] | None = None,
    top_k: int | None = None,
    model: str | None = None,
) -> dict:
    settings = load_settings()

    if top_k is None:
        top_k = settings["default_top_k"]

    chat_model = model if model else settings["anthropic_chat_model"]
    max_tokens = settings["anthropic_max_tokens"]

    resolved_phase = resolve_phase(user_query, phase)
    top_k = resolve_top_k(user_query, top_k)

    retrieved_chunks = search(
        query=user_query,
        phase=resolved_phase,
        top_k=top_k,
    )

    if not retrieved_chunks:
        return {
            "answer": FALLBACK_ANSWER,
            "sources": [],
            "retrieved_chunks": [],
            "resolved_phase": resolved_phase,
        }

    system_prompt = build_system_prompt()
    history_messages = trim_history(
        chat_history=chat_history,
        max_messages=settings["max_history_messages"],
    )
    user_message = build_user_message(
        user_query=user_query,
        retrieved_chunks=retrieved_chunks,
    )

    api_messages = list(history_messages)
    api_messages.append({"role": "user", "content": user_message})

    client = get_anthropic_client()
    response = client.messages.create(
        model=chat_model,
        system=system_prompt,
        messages=api_messages,
        max_tokens=max_tokens,
    )

    answer = ""
    for block in response.content:
        if block.type == "text":
            answer = block.text
            break

    if not answer or not answer.strip():
        answer = FALLBACK_ANSWER
    else:
        answer = answer.strip()

    return {
        "answer": answer,
        "sources": get_unique_sources(retrieved_chunks),
        "retrieved_chunks": retrieved_chunks,
        "resolved_phase": resolved_phase,
    }


def generate_answer_stream(
    user_query: str,
    phase: str | None = None,
    chat_history: list[dict] | None = None,
    top_k: int | None = None,
    model: str | None = None,
) -> dict:
    """
    Streaming versiyon. Dönen dict:
      - stream: generator (token'ları yield eder) veya None
      - fallback_answer: str veya None
      - sources, retrieved_chunks, resolved_phase
    """
    settings = load_settings()

    if top_k is None:
        top_k = settings["default_top_k"]

    chat_model = model if model else settings["anthropic_chat_model"]
    max_tokens = settings["anthropic_max_tokens"]

    resolved_phase = resolve_phase(user_query, phase)
    top_k = resolve_top_k(user_query, top_k)

    retrieved_chunks = search(
        query=user_query,
        phase=resolved_phase,
        top_k=top_k,
    )

    if not retrieved_chunks:
        return {
            "stream": None,
            "fallback_answer": FALLBACK_ANSWER,
            "sources": [],
            "retrieved_chunks": [],
            "resolved_phase": resolved_phase,
        }

    system_prompt = build_system_prompt()
    history_messages = trim_history(
        chat_history=chat_history,
        max_messages=settings["max_history_messages"],
    )
    user_message = build_user_message(
        user_query=user_query,
        retrieved_chunks=retrieved_chunks,
    )

    api_messages = list(history_messages)
    api_messages.append({"role": "user", "content": user_message})

    client = get_anthropic_client()
    stream = _make_anthropic_stream(
        client=client,
        model=chat_model,
        system=system_prompt,
        messages=api_messages,
        max_tokens=max_tokens,
    )

    return {
        "stream": stream,
        "fallback_answer": None,
        "sources": get_unique_sources(retrieved_chunks),
        "retrieved_chunks": retrieved_chunks,
        "resolved_phase": resolved_phase,
    }


def format_answer_for_cli(response: dict) -> str:
    lines: list[str] = []

    lines.append("========== CEVAP ==========")
    lines.append(response["answer"])
    lines.append("")

    lines.append(f"Tespit edilen faz: {response.get('resolved_phase')}")
    lines.append("")

    lines.append("======= KULLANILAN KAYNAKLAR =======")
    sources = response.get("sources", [])

    if not sources:
        lines.append("Kaynak bulunamadı.")
    else:
        for index, source in enumerate(sources, start=1):
            lines.append(
                f"[{index}] {source['source_file']} | Sayfa: {source['page_number']} | Faz: {source['phase']}"
            )

    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RAG chatbot with Anthropic API")

    parser.add_argument(
        "--query",
        required=True,
        help="Kullanıcı sorusu",
    )
    parser.add_argument(
        "--phase",
        choices=["basvuru", "staj_sureci", "rapor"],
        default=None,
        help="İsteğe bağlı faz filtresi",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Retriever sonuç sayısı",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    response = generate_answer(
        user_query=args.query,
        phase=args.phase,
        top_k=args.top_k,
    )

    print(format_answer_for_cli(response))


if __name__ == "__main__":
    main()
