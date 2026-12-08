"""API FastAPI : POST /ask répond à une question avec sources et mesures de latence."""
from __future__ import annotations
import json
import logging
import time
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import config
from .generate import generate
from .rag import MODES, cited_numbers, estimate_tokens, fit_to_budget
from .store import connect, search, embed
from contextlib import asynccontextmanager

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("ragcite")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Charge le modèle d'embeddings avant d'accepter du trafic : la première question n'attend plus.
    t0 = time.perf_counter()
    embed(["préchauffage"], kind="query")
    log.info(json.dumps({"event": "warmup", "ms": round((time.perf_counter() - t0) * 1000)}))
    yield


app = FastAPI(title="RagCite", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    tenant_id: str = "demo"
    mode: str = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    rerank: bool | None = None  # None = valeur par défaut de la configuration (RERANK)


@app.get("/health")
def health():
    with connect() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


@app.post("/ask")
def ask(body: Question):
    if body.mode not in MODES:
        raise HTTPException(400, f"mode doit être l'un de {sorted(MODES)}")

    use_reranker = config.RERANK if body.rerank is None else body.rerank
    t0 = time.perf_counter()
    with connect() as conn:
        hits = search(conn, body.question, body.tenant_id, body.mode, body.top_k, use_reranker)
    # Budget de jetons : on n'envoie au LLM, et on n'affiche, que les passages qui tiennent dans le budget.
    hits = fit_to_budget(hits, config.CONTEXT_TOKEN_BUDGET)
    t1 = time.perf_counter()

    answer, answer_mode, usage = generate(body.question, hits)
    t2 = time.perf_counter()

    result = {
        "answer": answer,
        "sources": [
            {"n": i, "title": h["title"], "source": h["source"], "score": round(float(h["score"]), 4),
             "rerank_score": round(h["rerank_score"], 4) if "rerank_score" in h else None}
            for i, h in enumerate(hits, start=1)
        ],
        "cited": sorted(cited_numbers(answer)),
        "timings_ms": {"retrieval": round((t1 - t0) * 1000), "generation": round((t2 - t1) * 1000)},
        "usage": usage,
        "generation": answer_mode,
    }
    # Journal structuré d'une ligne par requête : base de l'observabilité (latence, coût, citations).
    log.info(json.dumps({
        "event": "ask", "tenant": body.tenant_id, "mode": body.mode, "rerank": use_reranker,
        "answer_mode": answer_mode, "n_hits": len(hits),
        "context_tokens_est": sum(estimate_tokens(f"{h['title']}\n{h['content']}") for h in hits),
        "n_cited": len(result["cited"]), **result["timings_ms"],
        "tokens": usage.get("total_tokens") if usage else None,
    }))
    return result


app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "web", html=True), name="web")
