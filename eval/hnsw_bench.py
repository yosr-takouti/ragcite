"""Banc d'essai de l'index HNSW : rappel, latence et effet du filtre par partenaire.

Le jeu de documents d'ragcite est trop petit pour que PostgreSQL utilise l'index HNSW.
Ce script ajoute donc deux partenaires fictifs (bench et bench_b) avec des segments aux
vecteurs synthetiques, puis compare la recherche exacte (sans index) a la recherche HNSW.

Usage :
    python -m eval.hnsw_bench --load 20000     # cree les partenaires fictifs et leurs segments
    python -m eval.hnsw_bench                  # mesure rappel, latence et effet du filtre
    python -m eval.hnsw_bench --cleanup        # supprime tout ce que le script a cree
"""
from __future__ import annotations

import argparse
import statistics
import time

import numpy as np

from app.store import connect

TENANTS = ("bench", "bench_b")  # bench_b recoit un segment sur trois
DIM = 384
K = 20                          # taille du bassin de candidats demande par la recherche hybride
EF_VALUES = [10, 20, 40, 100, 200]
QUERIES = 50


def random_vectors(n: int, seed: int) -> np.ndarray:
    """Vecteurs regroupes en 200 themes, comme de vrais embeddings. Des vecteurs purement
    aleatoires n'ont aucune structure : c'est le pire cas pour un index approximatif."""
    rng = np.random.default_rng(seed)
    centers = np.random.default_rng(0).normal(size=(200, DIM))
    v = centers[rng.integers(0, 200, size=n)] + 0.6 * rng.normal(size=(n, DIM))
    v = v.astype(np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def load(n: int) -> None:
    with connect(admin=True) as conn:
        doc_ids = {}
        for t in TENANTS:
            conn.execute("INSERT INTO tenants (id, name) VALUES (%s, 'Banc d''essai HNSW') ON CONFLICT (id) DO NOTHING", (t,))
            doc_ids[t] = conn.execute(
                """INSERT INTO documents (tenant_id, title, source) VALUES (%s, 'Banc d''essai', 'bench')
                   ON CONFLICT (tenant_id, source) DO UPDATE SET title = EXCLUDED.title RETURNING id""",
                (t,),
            ).fetchone()[0]
            conn.execute("DELETE FROM chunks WHERE document_id = %s", (doc_ids[t],))
        t0 = time.perf_counter()
        with conn.cursor() as cur, cur.copy(
            "COPY chunks (tenant_id, document_id, position, content, embedding) FROM STDIN"
        ) as copy:
            for i, v in enumerate(random_vectors(n, seed=1)):
                t = TENANTS[1] if i % 3 == 1 else TENANTS[0]
                copy.write_row((t, doc_ids[t], i, f"segment synthetique {i}", "[" + ",".join(f"{x:.6f}" for x in v) + "]"))
        conn.execute("ANALYZE chunks")
        print(f"{n} segments charges en {time.perf_counter() - t0:.0f} s (l'index HNSW est mis a jour au fil de l'eau)")


def nearest(conn, emb, tenant: str | None, exact: bool = False, ef: int = 40, iterative: str = "off") -> tuple[list[int], float]:
    """Les K plus proches voisins, avec ou sans index, avec ou sans filtre par partenaire."""
    where = "WHERE tenant_id = %(tenant)s" if tenant else ""
    with conn.transaction():
        if exact:
            conn.execute("SET LOCAL enable_indexscan = off")
        conn.execute("SELECT set_config('hnsw.ef_search', %s, true), set_config('hnsw.iterative_scan', %s, true)",
                     (str(ef), iterative))
        t0 = time.perf_counter()
        rows = conn.execute(f"SELECT id FROM chunks {where} ORDER BY embedding <=> %(emb)s LIMIT %(k)s",
                            {"tenant": tenant, "emb": emb, "k": K}).fetchall()
        return [r[0] for r in rows], (time.perf_counter() - t0) * 1000


def p95(values: list[float]) -> float:
    return sorted(values)[int(len(values) * 0.95) - 1]


def measure() -> None:
    queries = random_vectors(QUERIES, seed=2)
    with connect(admin=True) as conn:
        n = conn.execute("SELECT count(*) FROM chunks WHERE tenant_id = ANY(%s)", (list(TENANTS),)).fetchone()[0]
        if n == 0:
            raise SystemExit("Aucun segment de banc d'essai. Lancez d'abord : python -m eval.hnsw_bench --load 20000")

        # 1. Rappel et latence selon ef_search (sans filtre : on mesure l'index seul).
        truth, exact_ms = [], []
        for q in queries:
            ids, ms = nearest(conn, q, None, exact=True)
            truth.append(set(ids))
            exact_ms.append(ms)
        print(f"1) Index seul : {n} segments, {QUERIES} requetes, {K} voisins demandes\n")
        print(f"{'methode':<22} {'rappel@20':>9} {'p50_ms':>7} {'p95_ms':>7}")
        print(f"{'exacte (sans index)':<22} {1.0:>9.3f} {statistics.median(exact_ms):>7.1f} {p95(exact_ms):>7.1f}")
        for ef in EF_VALUES:
            recalls, lat = [], []
            for q, t in zip(queries, truth):
                ids, ms = nearest(conn, q, None, ef=ef)
                recalls.append(len(t & set(ids)) / K)
                lat.append(ms)
            print(f"{'HNSW ef_search=' + str(ef):<22} {statistics.mean(recalls):>9.3f} {statistics.median(lat):>7.1f} {p95(lat):>7.1f}")

        # 2. Le piege du filtre : l'index trouve ef_search candidats, PUIS le filtre retire
        #    ceux des autres partenaires. Il peut rester moins de K resultats.
        tenant = TENANTS[1]
        print(f"\n2) Filtre sur le partenaire '{tenant}' ({K} resultats attendus par requete)\n")
        print(f"{'reglage':<44} {'resultats (moyenne)':>19} {'min':>4}")
        for label, ef, it in [("ef_search=40, iterative_scan=off", 40, "off"),
                              ("ef_search=100, iterative_scan=off", 100, "off"),
                              ("ef_search=100, iterative_scan=strict_order", 100, "strict_order")]:
            counts = [len(nearest(conn, q, tenant, ef=ef, iterative=it)[0]) for q in queries]
            print(f"{label:<44} {statistics.mean(counts):>19.1f} {min(counts):>4}")


def cleanup() -> None:
    with connect(admin=True) as conn:
        conn.execute("DELETE FROM documents WHERE tenant_id = ANY(%s)", (list(TENANTS),))
        conn.execute("DELETE FROM tenants WHERE id = ANY(%s)", (list(TENANTS),))
        conn.execute("VACUUM ANALYZE chunks")
    print("Partenaires de banc d'essai supprimes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--load", type=int, metavar="N", help="charger N segments synthetiques")
    parser.add_argument("--cleanup", action="store_true", help="supprimer les partenaires de banc d'essai")
    args = parser.parse_args()
    if args.cleanup:
        cleanup()
    elif args.load:
        load(args.load)
    else:
        measure()
