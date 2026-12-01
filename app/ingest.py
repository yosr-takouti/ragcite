"""Ingestion : lit data/docs/*.md|*.txt, découpe, calcule les embeddings et les stocke.

Usage : python -m app.ingest [--tenant demo] [--folder data/docs]
Relancer l'ingestion remplace les segments d'un document déjà présent (idempotent).
"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import config
from .rag import chunk_text, read_title, with_title
from .store import connect, embed


def ingest(folder: Path, tenant: str) -> None:
    files = sorted(p for p in folder.glob("**/*") if p.suffix in {".md", ".txt"})
    if not files:
        raise SystemExit(f"Aucun fichier .md ou .txt dans {folder}")
    with connect(admin=True) as conn, conn.cursor() as cur:
        for path in files:
            text = path.read_text(encoding="utf-8")
            title = read_title(path, text)
            chunks = chunk_text(text, config.CHUNK_WORDS, config.CHUNK_OVERLAP)
            vectors = embed([with_title(title, c) for c in chunks], kind="passage")
            cur.execute(
                """INSERT INTO documents (tenant_id, title, source) VALUES (%s, %s, %s)
                   ON CONFLICT (tenant_id, source) DO UPDATE SET title = EXCLUDED.title
                   RETURNING id""",
                (tenant, title, path.name),
            )
            doc_id = cur.fetchone()[0]
            cur.execute("DELETE FROM chunks WHERE document_id = %s", (doc_id,))
            cur.executemany(
                """INSERT INTO chunks (tenant_id, document_id, position, content, embedding)
                   VALUES (%s, %s, %s, %s, %s)""",
                [(tenant, doc_id, i, c, v) for i, (c, v) in enumerate(zip(chunks, vectors))],
            )
            print(f"{path.name}: {len(chunks)} segments")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", default="demo")
    parser.add_argument("--folder", default="data/docs")
    args = parser.parse_args()
    ingest(Path(args.folder), args.tenant)
