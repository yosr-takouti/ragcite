"""Tests d'etancheite multilocataire : un partenaire ne doit jamais voir les donnees d'un autre.

Ces tests ont besoin d'une vraie base PostgreSQL (schema.sql puis rls.sql deja executes).
Sans base disponible, ils sont ignores (skip) au lieu d'echouer.
"""
import os

import pytest

psycopg = pytest.importorskip("psycopg")

ADMIN_URL = os.getenv("DATABASE_URL", "postgresql://ragcite:ragcite@localhost:5432/ragcite")
APP_URL = os.getenv("APP_DATABASE_URL", "postgresql://ragcite_app:ragcite_app@localhost:5432/ragcite")
TENANTS = ("test_a", "test_b")
VECTOR = "[" + ",".join(["0"] * 383 + ["1"]) + "]"  # vecteur factice de 384 dimensions


@pytest.fixture(scope="module", autouse=True)
def two_tenants():
    """Cree deux partenaires de test avec un document chacun, puis les supprime a la fin."""
    try:
        admin = psycopg.connect(ADMIN_URL, autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL n'est pas disponible")
    with admin:
        for t in TENANTS:
            admin.execute("INSERT INTO tenants (id, name) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING", (t, t))
            doc_id = admin.execute(
                """INSERT INTO documents (tenant_id, title, source) VALUES (%s, %s, %s)
                   ON CONFLICT (tenant_id, source) DO UPDATE SET title = EXCLUDED.title RETURNING id""",
                (t, f"Document {t}", f"{t}.md"),
            ).fetchone()[0]
            admin.execute("DELETE FROM chunks WHERE document_id = %s", (doc_id,))
            admin.execute(
                """INSERT INTO chunks (tenant_id, document_id, position, content, embedding)
                   VALUES (%s, %s, 0, %s, %s::vector)""",
                (t, doc_id, f"Information confidentielle de {t}", VECTOR),
            )
    yield
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute("DELETE FROM documents WHERE tenant_id = ANY(%s)", (list(TENANTS),))
        admin.execute("DELETE FROM tenants WHERE id = ANY(%s)", (list(TENANTS),))


def run_as_app(sql, tenant=None, params=()):
    """Execute une requete avec le role applicatif, comme le fait l'API."""
    with psycopg.connect(APP_URL, autocommit=True) as conn, conn.transaction():
        if tenant is not None:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant,))
        return conn.execute(sql, params).fetchall()


def visible_tenants(tenant):
    rows = run_as_app("SELECT DISTINCT tenant_id FROM chunks WHERE tenant_id = ANY(%s)", tenant, (list(TENANTS),))
    return {r[0] for r in rows}


def test_app_role_is_subject_to_rls():
    rows = run_as_app("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
    assert rows == [(False, False)]


def test_each_tenant_sees_only_its_own_data():
    assert visible_tenants("test_a") == {"test_a"}
    assert visible_tenants("test_b") == {"test_b"}


def test_no_tenant_declared_sees_nothing():
    assert visible_tenants(None) == set()


def test_where_clause_cannot_bypass_the_policy():
    rows = run_as_app("SELECT count(*) FROM chunks WHERE tenant_id = 'test_b'", tenant="test_a")
    assert rows == [(0,)]


def test_tenant_setting_does_not_leak_to_next_transaction():
    with psycopg.connect(APP_URL, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', 'test_a', true)")
        rows = conn.execute("SELECT count(*) FROM chunks WHERE tenant_id = ANY(%s)", (list(TENANTS),)).fetchall()
    assert rows == [(0,)]


def test_app_role_cannot_write():
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        run_as_app("DELETE FROM chunks WHERE tenant_id = 'test_a'", tenant="test_a")
