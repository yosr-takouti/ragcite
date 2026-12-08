import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://ragcite:ragcite@localhost:5432/ragcite")

# Rôle applicatif utilisé par l'API : lecture seule et soumis à la Row-Level Security.
APP_DATABASE_URL = os.getenv("APP_DATABASE_URL", "postgresql://ragcite_app:ragcite_app@localhost:5432/ragcite")

# Modèle E5 multilingue : entraîné spécifiquement pour la recherche (question -> passage),
# plus précis que les modèles de paraphrase. Même dimension (384) : le schéma ne change pas.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
QUERY_PREFIX = os.getenv("QUERY_PREFIX", "query: ")
PASSAGE_PREFIX = os.getenv("PASSAGE_PREFIX", "passage: ")

# Tout fournisseur compatible avec l'API OpenAI : OpenAI, Azure OpenAI, ou un modèle local via Ollama
# (ex. LLM_BASE_URL=http://localhost:11434/v1, LLM_MODEL=llama3.2:3b) pour l'hébergement souverain.
LLM_BASE_URL = os.getenv("LLM_BASE_URL")  # None = API OpenAI par défaut
LLM_API_KEY = os.getenv("LLM_API_KEY", "")  # vide = mode extractif, sans LLM
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

# Segments plus courts : chaque segment porte une idée plus précise.
CHUNK_WORDS = int(os.getenv("CHUNK_WORDS", "120"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "30"))
RRF_K = int(os.getenv("RRF_K", "60"))

# Index HNSW : nombre de candidats explores par requete (rappel contre latence).
# Valeur choisie avec le banc d'essai eval/hnsw_bench.py : doit rester au-dessus du bassin de 20.
HNSW_EF_SEARCH = int(os.getenv("HNSW_EF_SEARCH", "100"))

# Reranker (cross-encoder multilingue) : relit les meilleurs passages avec la question.
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
RERANK_POOL = int(os.getenv("RERANK_POOL", "20"))  # passages relus par le reranker
RERANK = os.getenv("RERANK", "0") == "1"  

# Budget de jetons pour les passages envoyés au LLM (estimation prudente, voir rag.estimate_tokens).
CONTEXT_TOKEN_BUDGET = int(os.getenv("CONTEXT_TOKEN_BUDGET", "2000"))