"""Évaluation de la génération : compare plusieurs LLM sur les mêmes questions et les mêmes passages.

Pour chaque modèle :
- réponses citées : part des questions du corpus où la réponse du LLM est livrée (elle cite des sources
  qui existent, donc le garde-fou ne la remplace pas);
- bonne source citée : part des questions du corpus où le LLM cite le document attendu;
- refus correct : part des questions hors corpus où le LLM répond par la phrase de refus prévue,
  au lieu d'inventer une réponse;
- latence de génération (p50, p95) et jetons consommés par réponse.

La recherche est faite une seule fois par question, puis les mêmes passages sont donnés à chaque modèle :
on compare les LLM, pas la recherche.

Usage : python -m eval.run_generation --models llama3.2:3b qwen2.5:7b
Un LLM compatible OpenAI doit être configuré (LLM_BASE_URL, LLM_API_KEY).
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from app import config
from app.generate import generate, llm
from app.rag import cited_numbers, fit_to_budget, is_refusal
from app.store import connect, search

HERE = Path(__file__).parent


def load(name: str) -> list[dict]:
    return [json.loads(l) for l in (HERE / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def p95(values: list[float]) -> float:
    values = sorted(values)
    return values[max(0, int(len(values) * 0.95) - 1)]


def evaluate(model: str, corpus: list[tuple[dict, list[dict]]], outside: list[tuple[dict, list[dict]]]) -> dict:
    delivered = right_source = refused = 0
    latencies, tokens = [], []
    for item, hits in corpus:
        t0 = time.perf_counter()
        answer, mode, usage = generate(item["question"], hits, model=model)
        latencies.append(time.perf_counter() - t0)
        if usage:
            tokens.append(usage.get("total_tokens") or 0)
        if mode == "llm":
            delivered += 1
            cited_sources = {hits[n - 1]["source"] for n in cited_numbers(answer) if 1 <= n <= len(hits)}
            right_source += item["expected_source"] in cited_sources
        print(".", end="", flush=True)
    for item, hits in outside:
        t0 = time.perf_counter()
        answer, mode, usage = generate(item["question"], hits, model=model)
        latencies.append(time.perf_counter() - t0)
        refused += mode == "llm" and is_refusal(answer)
        print(".", end="", flush=True)
    print()
    n, m = len(corpus), len(outside)
    return {
        "modele": model,
        "reponses_citees": round(delivered / n, 3),
        "bonne_source": round(right_source / n, 3),
        "refus_correct": round(refused / m, 3) if m else None,
        "p50_s": round(statistics.median(latencies), 1),
        "p95_s": round(p95(latencies), 1),
        "jetons_moyens": round(statistics.mean(tokens)) if tokens else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=[config.LLM_MODEL])
    parser.add_argument("--n", type=int, default=None, help="limiter le nombre de questions du corpus (essai rapide)")
    args = parser.parse_args()
    if llm is None:
        raise SystemExit("Aucun LLM configuré : définissez LLM_BASE_URL, LLM_API_KEY et LLM_MODEL (voir le guide).")

    questions = load("questions.jsonl")[: args.n]
    outside_q = load("hors_corpus.jsonl")
    with connect() as conn:  # recherche faite une fois : tous les modèles reçoivent les mêmes passages
        corpus = [(q, fit_to_budget(search(conn, q["question"], top_k=5), config.CONTEXT_TOKEN_BUDGET)) for q in questions]
        outside = [(q, fit_to_budget(search(conn, q["question"], top_k=5), config.CONTEXT_TOKEN_BUDGET)) for q in outside_q]

    rows = []
    for model in args.models:
        print(f"{model} : {len(corpus) + len(outside)} questions")
        generate("échauffement", corpus[0][1][:1], model=model)  # charge le modèle en mémoire avant de mesurer
        rows.append(evaluate(model, corpus, outside))

    print(f"\n{len(corpus)} questions du corpus, {len(outside)} hors corpus")
    print(f"{'modèle':<16} {'citées':>7} {'bonne src':>10} {'refus':>6} {'p50_s':>6} {'p95_s':>6} {'jetons':>7}")
    for r in rows:
        print(f"{r['modele']:<16} {r['reponses_citees']:>7} {r['bonne_source']:>10} {str(r['refus_correct']):>6} "
              f"{r['p50_s']:>6} {r['p95_s']:>6} {str(r['jetons_moyens']):>7}")
    (HERE / "generation_results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
