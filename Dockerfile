FROM python:3.11-slim

WORKDIR /srv
ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1

# Version CPU de PyTorch : image plus légère, suffisante pour l'encodage des embeddings.
RUN pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY web ./web
COPY eval ./eval
COPY data ./data
# Schéma SQL et script d'initialisation, utilisés par le Job Kubernetes (k8s/init-job.yaml).
COPY db ./db
COPY scripts ./scripts

# Utilisateur non root (bonne pratique de sécurité).
RUN useradd --create-home appuser && chown -R appuser /srv
USER appuser

# Le modèle d'embeddings est téléchargé pendant la construction de l'image, puis le mode hors ligne
# est activé : le conteneur démarre sans appeler Hugging Face (plus rapide, et rien à télécharger en production).
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"
ENV HF_HUB_OFFLINE=1

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
