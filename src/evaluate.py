from __future__ import annotations

"""
Chatbot Değerlendirme Scripti
==============================
Modlar:
  auto            - Her soruyu chatbot'a gönderir, faz algılama + cevap kalitesi ölçer
  expected_phase  - Faz zorlanarak retrieval + cevap kalitesi ölçer
  retrieval       - Sadece retriever'ı test eder: MRR, Recall@K, Precision@K, cosine similarity

Kullanım:
  python src/evaluate.py --mode auto
  python src/evaluate.py --mode retrieval --top-k 5 --threshold 0.3
  python src/evaluate.py --mode retrieval --input tests/retrieval_cases.csv --top-k 5
"""

import argparse
import csv
import math
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# Proje kök dizinini sys.path'e ekle
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.chatbot import generate_answer
from src.retriever import distance_to_similarity, search


# ──────────────────────────────────────────────
# CSV yükleme
# ──────────────────────────────────────────────

def load_test_cases(csv_path: str) -> list[dict]:
    """test_cases.csv veya retrieval_cases.csv'yi okur."""
    cases: list[dict] = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cases.append({k: (v or "").strip() for k, v in row.items()})
    return cases


# ──────────────────────────────────────────────
# MRR / Recall / Precision hesaplama
# ──────────────────────────────────────────────

def compute_mrr(relevant_ranks: list[int]) -> float:
    """
    Mean Reciprocal Rank (MRR).
    relevant_ranks: İlgili dökümanların sıralamaları (1-indexed).
                    Bulunamazsa boş liste.
    """
    if not relevant_ranks:
        return 0.0
    first_relevant = min(relevant_ranks)
    return 1.0 / first_relevant


def compute_recall_at_k(relevant_found: int, total_relevant: int) -> float:
    """Recall@K = relevant bulunanlar / toplam relevant."""
    if total_relevant == 0:
        return 0.0
    return relevant_found / total_relevant


def compute_precision_at_k(relevant_found: int, k: int) -> float:
    """Precision@K = relevant bulunanlar / K."""
    if k == 0:
        return 0.0
    return relevant_found / k


def compute_ndcg_at_k(relevant_ranks: list[int], k: int) -> float:
    """
    NDCG@K — normalize edilmiş indirimli kümülatif kazanç.
    Binary relevance (1 ya da 0) varsayımıyla hesaplanır.
    """
    if not relevant_ranks:
        return 0.0

    # DCG
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank in relevant_ranks
        if rank <= k
    )

    # Ideal DCG (tüm relevant'lar ilk sıralarda olsaydı)
    ideal_relevant_count = min(len(relevant_ranks), k)
    idcg = sum(
        1.0 / math.log2(i + 2)
        for i in range(ideal_relevant_count)
    )

    if idcg == 0:
        return 0.0
    return dcg / idcg


# ──────────────────────────────────────────────
# Retrieval Evaluation Modu
# ──────────────────────────────────────────────

def run_retrieval_mode(
    cases: list[dict],
    top_k: int = 5,
    cosine_threshold: float = 0.0,
    limit: int | None = None,
) -> tuple[list[dict], dict]:
    """
    Retriever'ı doğrudan test eder.

    CSV formatı (retrieval_cases.csv):
      query, expected_phase, relevant_keywords
      "başvuru formu nedir?", basvuru, "başvuru formu; onay belgesi"

    relevant_keywords: ';' ile ayrılmış anahtar kelimeler.
    Bir chunk bu kelimelerden birini içeriyorsa "relevant" sayılır.
    """
    results: list[dict] = []
    test_cases = cases[:limit] if limit else cases

    all_mrr: list[float] = []
    all_recall: list[float] = []
    all_precision: list[float] = []
    all_ndcg: list[float] = []
    all_similarity: list[float] = []

    for index, case in enumerate(test_cases, start=1):
        query = case.get("query", "").strip()
        if not query:
            continue

        expected_phase = case.get("expected_phase", "").strip() or None
        raw_keywords = case.get("relevant_keywords", "") or case.get("notes", "")
        keywords = [kw.strip().lower() for kw in raw_keywords.split(";") if kw.strip()]

        print(f"\n[{index}/{len(test_cases)}] {query[:80]}")
        print(f"    Faz: {expected_phase} | Anahtar kelimeler: {keywords}")

        start_time = time.time()

        try:
            chunks = search(query=query, phase=expected_phase, top_k=top_k)
            elapsed = round(time.time() - start_time, 2)

            # Similarity hesapla
            similarities = [distance_to_similarity(c.distance) for c in chunks]

            # Threshold filtresi: eşiğin altındaki chunk'ları dışla
            if cosine_threshold > 0:
                chunks_above = [
                    c for c, s in zip(chunks, similarities)
                    if s >= cosine_threshold
                ]
                filtered_out = len(chunks) - len(chunks_above)
            else:
                chunks_above = chunks
                filtered_out = 0

            # Ortalama similarity
            avg_sim = round(sum(similarities) / len(similarities), 4) if similarities else 0.0
            max_sim = round(max(similarities), 4) if similarities else 0.0
            min_sim = round(min(similarities), 4) if similarities else 0.0

            # Relevant chunk tespiti (keyword bazlı)
            relevant_ranks: list[int] = []
            if keywords:
                for chunk in chunks:
                    doc_lower = chunk.document.lower()
                    if any(kw in doc_lower for kw in keywords):
                        relevant_ranks.append(chunk.rank)

            # Metrik hesaplama
            mrr = compute_mrr(relevant_ranks) if keywords else None
            recall = compute_recall_at_k(len(relevant_ranks), max(1, len(keywords))) if keywords else None
            precision = compute_precision_at_k(len(relevant_ranks), top_k) if keywords else None
            ndcg = compute_ndcg_at_k(relevant_ranks, top_k) if keywords else None

            # Kayıt
            row = {
                "query": query,
                "expected_phase": expected_phase or "",
                "top_k": top_k,
                "retrieved": len(chunks),
                "above_threshold": len(chunks_above),
                "filtered_out": filtered_out,
                "avg_cosine_sim": avg_sim,
                "max_cosine_sim": max_sim,
                "min_cosine_sim": min_sim,
                "relevant_found": len(relevant_ranks),
                "relevant_ranks": ";".join(str(r) for r in relevant_ranks),
                "mrr": round(mrr, 4) if mrr is not None else "N/A",
                "recall_at_k": round(recall, 4) if recall is not None else "N/A",
                "precision_at_k": round(precision, 4) if precision is not None else "N/A",
                "ndcg_at_k": round(ndcg, 4) if ndcg is not None else "N/A",
                "elapsed_seconds": elapsed,
                "top1_source": chunks[0].metadata.get("source_file", "") if chunks else "",
                "top1_page": chunks[0].metadata.get("page_number", "") if chunks else "",
                "top1_preview": chunks[0].document[:200].replace("\n", " ") if chunks else "",
                "error": "",
            }
            results.append(row)

            # Toplam metrik listelerine ekle
            all_similarity.append(avg_sim)
            if mrr is not None:
                all_mrr.append(mrr)
            if recall is not None:
                all_recall.append(recall)
            if precision is not None:
                all_precision.append(precision)
            if ndcg is not None:
                all_ndcg.append(ndcg)

            mrr_text = f"{mrr:.3f}" if mrr is not None else "N/A"
            recall_text = f"{recall:.3f}" if recall is not None else "N/A"
            print(f"    ✓ Süre: {elapsed}s | Avg sim: {avg_sim:.3f} | MRR: {mrr_text} | Recall: {recall_text}")

        except Exception as exc:
            elapsed = round(time.time() - start_time, 2)
            results.append({
                "query": query,
                "expected_phase": expected_phase or "",
                "top_k": top_k,
                "retrieved": 0,
                "above_threshold": 0,
                "filtered_out": 0,
                "avg_cosine_sim": 0.0,
                "max_cosine_sim": 0.0,
                "min_cosine_sim": 0.0,
                "relevant_found": 0,
                "relevant_ranks": "",
                "mrr": "ERROR",
                "recall_at_k": "ERROR",
                "precision_at_k": "ERROR",
                "ndcg_at_k": "ERROR",
                "elapsed_seconds": elapsed,
                "top1_source": "",
                "top1_page": "",
                "top1_preview": "",
                "error": str(exc),
            })
            print(f"    ✗ HATA: {exc}")

    # Özet metrikler
    summary = {
        "total": len(results),
        "errors": sum(1 for r in results if r.get("error")),
        "avg_cosine_similarity": round(sum(all_similarity) / len(all_similarity), 4) if all_similarity else 0.0,
        "mean_mrr": round(sum(all_mrr) / len(all_mrr), 4) if all_mrr else None,
        "mean_recall_at_k": round(sum(all_recall) / len(all_recall), 4) if all_recall else None,
        "mean_precision_at_k": round(sum(all_precision) / len(all_precision), 4) if all_precision else None,
        "mean_ndcg_at_k": round(sum(all_ndcg) / len(all_ndcg), 4) if all_ndcg else None,
        "cosine_threshold": cosine_threshold,
        "top_k": top_k,
    }

    return results, summary


# ──────────────────────────────────────────────
# Auto Modu
# ──────────────────────────────────────────────

def run_auto_mode(cases: list[dict], limit: int | None = None) -> list[dict]:
    """
    Auto mod: Her soruyu chatbot'a gönderir, cevap + faz bilgisini kaydeder.
    Otomatik faz algılama kullanılır.
    """
    results: list[dict] = []
    test_cases = cases[:limit] if limit else cases

    for index, case in enumerate(test_cases, start=1):
        query = case.get("query", "").strip()
        if not query:
            continue

        print(f"\n[{index}/{len(test_cases)}] {query[:80]}")

        start_time = time.time()

        try:
            response = generate_answer(user_query=query, phase=None)
            elapsed = round(time.time() - start_time, 2)
            answer = response.get("answer", "")
            resolved_phase = response.get("resolved_phase")
            sources = response.get("sources", [])
            source_files = "; ".join(s.get("source_file", "") for s in sources)

            results.append({
                "category": case.get("category", ""),
                "query": query,
                "expected_phase": case.get("expected_phase", ""),
                "resolved_phase": resolved_phase or "",
                "phase_match": (
                    "YES" if case.get("expected_phase") == resolved_phase
                    else "NO" if case.get("expected_phase")
                    else "N/A"
                ),
                "answer_preview": answer[:300].replace("\n", " "),
                "source_files": source_files,
                "elapsed_seconds": elapsed,
                "error": "",
                "notes": case.get("notes", ""),
            })

            print(f"    ✓ Faz: {resolved_phase} | Süre: {elapsed}s")

        except Exception as exc:
            elapsed = round(time.time() - start_time, 2)
            results.append({
                "category": case.get("category", ""),
                "query": query,
                "expected_phase": case.get("expected_phase", ""),
                "resolved_phase": "",
                "phase_match": "ERROR",
                "answer_preview": "",
                "source_files": "",
                "elapsed_seconds": elapsed,
                "error": str(exc),
                "notes": case.get("notes", ""),
            })
            print(f"    ✗ HATA: {exc}")

    return results


# ──────────────────────────────────────────────
# Expected Phase Modu
# ──────────────────────────────────────────────

def run_expected_phase_mode(cases: list[dict], limit: int | None = None) -> list[dict]:
    """Faz zorlanarak retrieval + cevap kalitesi ölçer."""
    results: list[dict] = []
    test_cases = cases[:limit] if limit else cases

    for index, case in enumerate(test_cases, start=1):
        query = case.get("query", "").strip()
        expected_phase = case.get("expected_phase", "").strip() or None
        if not query:
            continue

        print(f"\n[{index}/{len(test_cases)}] phase={expected_phase} | {query[:80]}")

        start_time = time.time()

        try:
            response = generate_answer(user_query=query, phase=expected_phase)
            elapsed = round(time.time() - start_time, 2)
            answer = response.get("answer", "")
            resolved_phase = response.get("resolved_phase")
            sources = response.get("sources", [])
            source_files = "; ".join(s.get("source_file", "") for s in sources)

            results.append({
                "category": case.get("category", ""),
                "query": query,
                "forced_phase": expected_phase or "",
                "resolved_phase": resolved_phase or "",
                "answer_preview": answer[:300].replace("\n", " "),
                "source_files": source_files,
                "elapsed_seconds": elapsed,
                "error": "",
                "notes": case.get("notes", ""),
            })

            print(f"    ✓ Süre: {elapsed}s")

        except Exception as exc:
            elapsed = round(time.time() - start_time, 2)
            results.append({
                "category": case.get("category", ""),
                "query": query,
                "forced_phase": expected_phase or "",
                "resolved_phase": "",
                "answer_preview": "",
                "source_files": "",
                "elapsed_seconds": elapsed,
                "error": str(exc),
                "notes": case.get("notes", ""),
            })
            print(f"    ✗ HATA: {exc}")

    return results


# ──────────────────────────────────────────────
# Sonuç kaydetme + özet yazdırma
# ──────────────────────────────────────────────

def save_results(results: list[dict], output_path: str) -> None:
    if not results:
        print("[UYARI] Kaydedilecek sonuç yok.")
        return
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)
    print(f"\n[OK] Sonuçlar kaydedildi: {output}")


def print_summary(results: list[dict], mode: str, retrieval_summary: dict | None = None) -> None:
    total = len(results)
    errors = sum(1 for r in results if r.get("error"))
    valid = total - errors

    print("\n" + "=" * 50)
    print("  DEĞERLENDİRME ÖZETİ")
    print("=" * 50)
    print(f"  Mod              : {mode}")
    print(f"  Toplam test      : {total}")
    print(f"  Başarılı         : {valid}")
    print(f"  Hata             : {errors}")

    if mode == "auto" and results:
        matches = sum(1 for r in results if r.get("phase_match") == "YES")
        mismatches = sum(1 for r in results if r.get("phase_match") == "NO")
        times = [r["elapsed_seconds"] for r in results if isinstance(r.get("elapsed_seconds"), (int, float))]
        avg_time = round(sum(times) / len(times), 2) if times else 0
        print(f"  Faz doğru        : {matches}")
        print(f"  Faz yanlış       : {mismatches}")
        if matches + mismatches > 0:
            accuracy = matches / (matches + mismatches)
            print(f"  Faz doğruluk     : {accuracy:.1%}")
        print(f"  Ort. yanıt süresi: {avg_time}s")

    if mode == "retrieval" and retrieval_summary:
        s = retrieval_summary
        print(f"  Top-K            : {s['top_k']}")
        print(f"  Cosine threshold : {s['cosine_threshold']}")
        print(f"  Ort. Cosine Sim. : {s['avg_cosine_similarity']:.4f}")
        if s["mean_mrr"] is not None:
            print(f"  MRR              : {s['mean_mrr']:.4f}")
        if s["mean_recall_at_k"] is not None:
            print(f"  Recall@{s['top_k']}         : {s['mean_recall_at_k']:.4f}")
        if s["mean_precision_at_k"] is not None:
            print(f"  Precision@{s['top_k']}      : {s['mean_precision_at_k']:.4f}")
        if s["mean_ndcg_at_k"] is not None:
            print(f"  NDCG@{s['top_k']}           : {s['mean_ndcg_at_k']:.4f}")

        # Threshold analizi
        above = sum(r.get("above_threshold", 0) for r in results)
        total_retrieved = sum(r.get("retrieved", 0) for r in results)
        if total_retrieved > 0:
            pass_rate = above / total_retrieved
            print(f"  Threshold geçme  : {pass_rate:.1%} ({above}/{total_retrieved} chunk)")

    print("=" * 50 + "\n")


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Chatbot toplu test/değerlendirme",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Örnekler:
  python src/evaluate.py --mode auto
  python src/evaluate.py --mode retrieval --top-k 5 --threshold 0.3
  python src/evaluate.py --mode retrieval --input tests/retrieval_cases.csv
        """,
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=["auto", "expected_phase", "retrieval"],
        help="Test modu",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="Test soruları CSV (varsayılan: mod'a göre seçilir)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Sonuçların yazılacağı CSV dosyası",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Çalıştırılacak maksimum test sayısı",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Retrieval modu: döndürülecek chunk sayısı (varsayılan: 5)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.0,
        help="Retrieval modu: minimum cosine similarity eşiği 0-1 arası (varsayılan: 0.0 = kapalı)",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()

    # Varsayılan input
    if args.input is None:
        if args.mode == "retrieval":
            args.input = "tests/retrieval_cases.csv"
        else:
            args.input = "tests/test_cases.csv"

    # Varsayılan output
    if args.output is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.output = f"tests/results/eval_{args.mode}_{timestamp}.csv"

    print(f"[INFO] Mod       : {args.mode}")
    print(f"[INFO] Girdi     : {args.input}")
    print(f"[INFO] Çıktı     : {args.output}")

    cases = load_test_cases(args.input)
    print(f"[INFO] Test sayısı: {len(cases)}")
    if args.limit:
        print(f"[INFO] Limit     : {args.limit}")

    retrieval_summary = None

    if args.mode == "auto":
        results = run_auto_mode(cases, limit=args.limit)
    elif args.mode == "expected_phase":
        results = run_expected_phase_mode(cases, limit=args.limit)
    elif args.mode == "retrieval":
        print(f"[INFO] Top-K     : {args.top_k}")
        print(f"[INFO] Threshold : {args.threshold}")
        results, retrieval_summary = run_retrieval_mode(
            cases,
            top_k=args.top_k,
            cosine_threshold=args.threshold,
            limit=args.limit,
        )

    save_results(results, args.output)
    print_summary(results, args.mode, retrieval_summary)


if __name__ == "__main__":
    main()
