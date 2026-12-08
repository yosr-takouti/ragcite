"""Génération de la réponse : appel au LLM, garde-fou de sortie et repli extractif."""
from __future__ import annotations

import json
import logging

from openai import OpenAI

from . import config
from .rag import build_messages, extractive_answer, is_grounded

log = logging.getLogger("ragcite")

NO_SOURCE = "Je n'ai trouvé aucune source pertinente pour cette question."

# Sans clé configurée, l'API reste utilisable en mode extractif (pratique pour une démo hors ligne).
llm = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY) if config.LLM_API_KEY else None


def generate(question: str, hits: list[dict], model: str | None = None) -> tuple[str, str, dict | None]:
    """Retourne (réponse, mode de réponse, consommation de jetons).

    model : nom du modèle à utiliser (par défaut LLM_MODEL), utile pour comparer deux LLM.
    Modes : « llm » (réponse du LLM acceptée), « extractive » (aucun LLM configuré),
    « extractive_fallback » (le fournisseur LLM a échoué), « extractive_guard » (la réponse du LLM
    ne citait pas les sources : elle est remplacée), « none » (aucune source trouvée).
    """
    if not hits:
        return NO_SOURCE, "none", None
    if llm is None:
        return extractive_answer(hits, question), "extractive", None
    try:
        resp = llm.chat.completions.create(
            model=model or config.LLM_MODEL, messages=build_messages(question, hits), temperature=0
        )
    except Exception as exc:  # fournisseur indisponible : on répond quand même, à partir des sources
        log.warning(json.dumps({"event": "llm_error", "error": type(exc).__name__}))
        return extractive_answer(hits, question), "extractive_fallback", None
    answer = resp.choices[0].message.content or ""
    usage = resp.usage.model_dump() if resp.usage else None
    if not is_grounded(answer, len(hits)):
        # Une réponse sans citation valable est le signe d'une hallucination ou d'une injection réussie.
        log.warning(json.dumps({"event": "guard_blocked", "answer_start": answer[:80]}))
        return extractive_answer(hits, question), "extractive_guard", usage
    return answer, "llm", usage
