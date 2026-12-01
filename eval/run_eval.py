"""Évaluation de la recherche : compare les modes sur un jeu d'essai, sans appeler le LLM.

Métriques par mode : hit@1 (la bonne source arrive en premier), hit@k (la bonne source est dans
les k premiers résultats), MRR (rang moyen réciproque de la bonne source), latence p50 et p95.

Un mode suivi de « +rerank » ajoute le reranker après la recherche (ex. hybrid+rerank).

Usage : python -m eval.run_eval [--k 5] [--modes hybrid vector text hybrid+rerank] [--min-hit 0.7]
Avec --min-hit, le script échoue si le mode hybride passe sous le seuil : la CI bloque alors
tout changement qui dégrade la pertinence.

Note perso: J'active le reranker par défaut seulement si, par rapport à hybrid : 1) hit@5 ne baisse pas; 2) hit@1 ne baisse pas; 3) le MRR monte d'au moins 0,01; 4) la latence p95 de hybrid+rerank reste sous 500 ms.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from app.rag import MODES
from app.store import connect, search

HERE = Path(__file__).parent


def parse_mode(mode: str) -> tuple[str, bool]:
    """« hybrid+rerank » -> ("hybrid", True); « vector » -> ("vector", False)."""
    base, _, extra = mode.partition("+")
    if base not in MODES or extra not in ("", "rerank"):
        raise SystemExit(f"Mode inconnu : {mode}. Exemples : hybrid, vector, text, hybrid+rerank")
    return base, extra == "rerank"


def evaluate(conn, questions: list[dict], mode: str, k: int) -> dict:
    base, use_reranker = parse_mode(mode)
    first, hits, rr, latencies = 0, 0, [], []
    for item in questions:
        t0 = time.perf_counter()
        results = search(conn, item["question"], mode=base, top_k=k, use_reranker=use_reranker)
        latencies.append((time.perf_counter() - t0) * 1000)
        sources = [r["source"] for r in results]
        if item["expected_source"] in sources:
            rank = sources.index(item["expected_source"]) + 1
            hits += 1
            first += rank == 1
            rr.append(1 / rank)
        else:
            rr.append(0.0)
    latencies.sort()
    return {
        "mode": mode,
        "hit@1": round(first / len(questions), 3),
        f"hit@{k}": round(hits / len(questions), 3),
        "mrr": round(statistics.mean(rr), 3),
        "p50_ms": round(statistics.median(latencies)),
        "p95_ms": round(latencies[max(0, int(len(latencies) * 0.95) - 1)]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--modes", nargs="+", default=["hybrid", "vector", "text"])
    parser.add_argument("--min-hit", type=float, default=None)
    args = parser.parse_args()

    questions = [json.loads(line) for line in (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    with connect() as conn:
        # Charge les modèles avant de mesurer la latence.
        search(conn, "échauffement", top_k=1, use_reranker=any(parse_mode(m)[1] for m in args.modes))
        rows = [evaluate(conn, questions, m, args.k) for m in args.modes]

    print(f"{len(questions)} questions, k={args.k}")
    print(f"{'mode':<14} {'hit@1':>6} {'hit@k':>6} {'mrr':>6} {'p50_ms':>7} {'p95_ms':>7}")
    for r in rows:
        print(f"{r['mode']:<14} {r['hit@1']:>6} {r[f'hit@{args.k}']:>6} {r['mrr']:>6} {r['p50_ms']:>7} {r['p95_ms']:>7}")
    (HERE / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.min_hit is not None:
        hybrid = next((r for r in rows if r["mode"] == "hybrid"), None)
        if hybrid and hybrid[f"hit@{args.k}"] < args.min_hit:
            sys.exit(f"Échec : hit@{args.k} hybride {hybrid[f'hit@{args.k}']} < seuil {args.min_hit}")


if __name__ == "__main__":
    main()
