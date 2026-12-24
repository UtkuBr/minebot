from __future__ import annotations

import argparse
import re
from functools import lru_cache


PHASE_KEYWORDS = {
    "basvuru": [
        # Türkçe
        "başvuru",
        "basvuru",
        "evrak",
        "belge",
        "form",
        "sigorta",
        "onay",
        "kurum onayı",
        "başvuru formu",
        "staj yeri",
        "kabul",
        "mülakat",
        "mülakatı",
        "staj bulma",
        # English
        "application",
        "apply",
        "document",
        "insurance",
        "approval",
        "application form",
        "internship place",
        "summer practice place",
        "acceptance",
        "interview",
        "find internship",
        "required documents",
    ],
    "staj_sureci": [
        # Türkçe
        "stajdayım",
        "staj süreci",
        "staj sureci",
        "devam",
        "puantaj",
        "izin",
        "günlük",
        "gunluk",
        "devam çizelgesi",
        "imza",
        "kurumdaki süreç",
        "staj sırasında",
        "staj esnasında",
        # English
        "during internship",
        "during summer practice",
        "during the summer practice",
        "internship process",
        "attendance",
        "attendance sheet",
        "daily log",
        "signature",
        "leave",
        "working hours",
    ],
    "rapor": [
        # Türkçe
        "rapor",
        "raporu",
        "rapor yazımı",
        "rapor yazimi",
        "kapak",
        "içindekiler",
        "icindekiler",
        "teslim",
        "değerlendirme formu",
        "degerlendirme formu",
        "rapor formatı",
        "rapor formati",
        "staj defteri",
        "sonuç bölümü",
        "sonuc bolumu",
        # English
        "report",
        "report writing",
        "report template",
        "cover page",
        "table of contents",
        "submission",
        "evaluation form",
        "report format",
        "conclusion",
        "plagiarism",
        "reference",
        "apa",
        "mining report",
    ],
}


_MAX_QUERY_LEN = 2000


def normalize_text(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"\s+", " ", text)
    return text


# Türkçe ekler yüzünden anahtarlar kelime başından eşleşir ("rapor" → "raporumu").
# Bu kısa anahtarlar ise başka kelimelerin başına da denk geldiği için tam kelime
# olarak aranır ("apa", "form" → "format" değil).
_WHOLE_WORD = {"apa": r"\bapa\b", "form": r"\bform(?!at)"}


@lru_cache(maxsize=None)
def _keyword_pattern(keyword: str) -> re.Pattern[str]:
    return re.compile(_WHOLE_WORD.get(keyword, r"\b" + re.escape(keyword)))


def score_phases(query: str) -> dict[str, int]:
    normalized = normalize_text(query[:_MAX_QUERY_LEN])
    scores: dict[str, int] = {
        "basvuru": 0,
        "staj_sureci": 0,
        "rapor": 0,
    }

    for phase, keywords in PHASE_KEYWORDS.items():
        for keyword in keywords:
            if _keyword_pattern(keyword).search(normalized):
                # Çok kelimeli anahtarları biraz daha güçlü say
                scores[phase] += 2 if " " in keyword else 1

    return scores


def detect_phase_from_query(query: str) -> str | None:
    scores = score_phases(query)

    sorted_scores = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_phase, best_score = sorted_scores[0]
    second_score = sorted_scores[1][1]

    if best_score == 0:
        return None

    if best_score == second_score:
        return None

    return best_phase


def explain_phase_detection(query: str) -> dict:
    scores = score_phases(query)
    detected_phase = detect_phase_from_query(query)

    return {
        "query": query,
        "scores": scores,
        "detected_phase": detected_phase,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Phase router")
    parser.add_argument("--query", required=True, help="Kullanıcı sorgusu")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = explain_phase_detection(args.query)

    print("========== PHASE ROUTER ==========")
    print(f"Sorgu          : {result['query']}")
    print(f"Skorlar        : {result['scores']}")
    print(f"Tespit edilen  : {result['detected_phase']}")
    print("==================================")


if __name__ == "__main__":
    main()
