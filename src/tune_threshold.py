"""
Cosine Similarity Threshold Otomatik Kalibrasyon
=================================================
Farklı threshold değerlerini test eder, en iyi sonucu verenini
otomatik olarak .env dosyasına yazar.

Kullanım:
  python src/tune_threshold.py
"""
from __future__ import annotations

import csv
import math
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.retriever import distance_to_similarity, search


THRESHOLDS_TO_TEST = [0.0, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50]
TOP_K = 5
CSV_PATH = "tests/retrieval_cases.csv"
ENV_PATH = ".env"


# ──────────────────────────────────────────────
# CSV yükleme
# ──────────────────────────────────────────────

def load_cases() -> list[dict]:
    path = Path(CSV_PATH)
    if not path.exists():
        print(f"[HATA] {CSV_PATH} bulunamadı.")
        sys.exit(1)
    cases = []
    with open(path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cases.append({k: (v or "").strip() for k, v in row.items()})
    return cases


# ──────────────────────────────────────────────
# Tek threshold için metrik hesaplama
# ──────────────────────────────────────────────

def evaluate_threshold(cases: list[dict], threshold: float) -> dict:
    all_mrr: list[float] = []
    all_recall: list[float] = []
    all_sim: list[float] = []
    errors = 0
    filtered_total = 0
    retrieved_total = 0

    for case in cases:
        query = case.get("query", "").strip()
        if not query:
            continue

        phase = case.get("expected_phase", "").strip() or None
        keywords = [
            kw.strip().lower()
            for kw in case.get("relevant_keywords", "").split(";")
            if kw.strip()
        ]

        try:
            # Threshold uygulamadan al (ham chunks)
            chunks = search(query=query, phase=phase, top_k=TOP_K, cosine_threshold=0.0)
            retrieved_total += len(chunks)

            # Similarity hesapla
            sims = [distance_to_similarity(c.distance) for c in chunks]
            if sims:
                all_sim.append(sum(sims) / len(sims))

            # Threshold filtrele
            chunks_above = [c for c, s in zip(chunks, sims) if s >= threshold]
            filtered_total += len(chunks) - len(chunks_above)

            # MRR ve Recall (threshold'suz sıralamaya göre)
            if keywords:
                relevant_ranks = [
                    c.rank for c in chunks_above
                    if any(kw in c.document.lower() for kw in keywords)
                ]
                # MRR
                mrr = 1.0 / min(relevant_ranks) if relevant_ranks else 0.0
                all_mrr.append(mrr)
                # Recall
                recall = len(relevant_ranks) / max(1, len(keywords))
                all_recall.append(min(1.0, recall))

        except Exception as exc:
            errors += 1
            print(f"  [UYARI] Hata ({query[:40]}): {exc}")

    return {
        "threshold": threshold,
        "mean_mrr": round(sum(all_mrr) / len(all_mrr), 4) if all_mrr else 0.0,
        "mean_recall": round(sum(all_recall) / len(all_recall), 4) if all_recall else 0.0,
        "avg_cosine_sim": round(sum(all_sim) / len(all_sim), 4) if all_sim else 0.0,
        "filtered_ratio": round(filtered_total / retrieved_total, 4) if retrieved_total else 0.0,
        "errors": errors,
    }


# ──────────────────────────────────────────────
# Kombine skor
# ──────────────────────────────────────────────

def combined_score(result: dict) -> float:
    """
    MRR ve Recall'u birleştiren F-score benzeri metrik.
    Fazla filtreleme ceza alır (filtered_ratio > 0.5 ise skor düşer).
    """
    mrr = result["mean_mrr"]
    recall = result["mean_recall"]

    if mrr + recall == 0:
        return 0.0

    f1 = 2 * mrr * recall / (mrr + recall)

    # Yarısından fazla chunk filtreleniyorsa ceza uygula
    penalty = max(0.0, result["filtered_ratio"] - 0.5)
    return round(f1 * (1.0 - penalty), 4)


# ──────────────────────────────────────────────
# .env güncelleme
# ──────────────────────────────────────────────

def update_env(threshold: float) -> None:
    env_path = Path(ENV_PATH)
    if not env_path.exists():
        print(f"[UYARI] {ENV_PATH} bulunamadı, yazılamadı.")
        return

    lines = env_path.read_text(encoding="utf-8").splitlines()
    updated = False
    new_lines = []

    for line in lines:
        if line.startswith("COSINE_THRESHOLD="):
            new_lines.append(f"COSINE_THRESHOLD={threshold}")
            updated = True
        else:
            new_lines.append(line)

    if not updated:
        new_lines.append(f"COSINE_THRESHOLD={threshold}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    print(f"\n[OK] .env güncellendi: COSINE_THRESHOLD={threshold}")


# ──────────────────────────────────────────────
# Ana akış
# ──────────────────────────────────────────────

def main() -> None:
    load_dotenv()
    cases = load_cases()
    total = len(cases)
    print(f"[INFO] {total} test sorusu yüklendi.")
    print(f"[INFO] Test edilecek threshold değerleri: {THRESHOLDS_TO_TEST}")
    print(f"[INFO] Top-K: {TOP_K}\n")

    results: list[dict] = []

    for i, threshold in enumerate(THRESHOLDS_TO_TEST, 1):
        print(f"[{i}/{len(THRESHOLDS_TO_TEST)}] Threshold={threshold} test ediliyor...")
        start = time.time()
        result = evaluate_threshold(cases, threshold)
        result["elapsed"] = round(time.time() - start, 1)
        result["score"] = combined_score(result)
        results.append(result)

        print(
            f"    MRR={result['mean_mrr']:.3f}  "
            f"Recall={result['mean_recall']:.3f}  "
            f"Avg-Sim={result['avg_cosine_sim']:.3f}  "
            f"Filtered={result['filtered_ratio']:.1%}  "
            f"Score={result['score']:.3f}"
        )

    # Sonuç tablosu
    print("\n" + "=" * 70)
    print(f"  {'Threshold':>9}  {'MRR':>6}  {'Recall':>7}  {'Sim':>6}  {'Filtered':>9}  {'Score':>6}")
    print("  " + "-" * 66)
    for r in results:
        print(
            f"  {r['threshold']:>9.2f}  "
            f"{r['mean_mrr']:>6.3f}  "
            f"{r['mean_recall']:>7.3f}  "
            f"{r['avg_cosine_sim']:>6.3f}  "
            f"{r['filtered_ratio']:>9.1%}  "
            f"{r['score']:>6.3f}"
        )
    print("=" * 70)

    # En iyi threshold
    best = max(results, key=lambda r: r["score"])
    print(f"\n✅ En iyi threshold: {best['threshold']}")
    print(
        f"   MRR={best['mean_mrr']:.3f}  "
        f"Recall={best['mean_recall']:.3f}  "
        f"Score={best['score']:.3f}"
    )

    # .env'e yaz
    update_env(best["threshold"])

    # Sonuçları CSV'ye kaydet
    out_path = Path("tests/results/threshold_tuning.csv")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)
    print(f"[OK] Detaylı sonuçlar: {out_path}")


if __name__ == "__main__":
    main()
