"""Initialise la base dans Kubernetes : schéma, RLS, mot de passe du compte applicatif, puis ingestion.

Lancé par le Job k8s/init-job.yaml. Tout vient des variables d'environnement (Secret Kubernetes) :
rien n'est demandé au clavier et aucun mot de passe n'est écrit dans Git.
Chaque étape est idempotente : relancer le Job ne casse rien.
"""
import os
import subprocess
import sys
import time

import psycopg
from psycopg import sql

admin_url = os.environ["DATABASE_URL"]
app_password = os.environ["APP_DB_PASSWORD"]

# La base peut démarrer après le Job : on réessaie pendant environ 2 minutes.
for attempt in range(40):
    try:
        conn = psycopg.connect(admin_url, autocommit=True)
        break
    except psycopg.OperationalError:
        print(f"Base pas encore prête (essai {attempt + 1}), nouvel essai dans 3 s")
        time.sleep(3)
else:
    sys.exit("La base ne répond pas : vérifiez le pod ragcite-db-0.")

with conn:
    for path in ("db/schema.sql", "db/rls.sql"):
        with open(path, encoding="utf-8") as f:
            conn.execute(f.read())
        print(f"{path} : OK")
    # rls.sql crée ragcite_app avec un mot de passe de développement ; on le remplace par celui du Secret.
    conn.execute(sql.SQL("ALTER ROLE ragcite_app PASSWORD {}").format(sql.Literal(app_password)))
    print("Mot de passe de ragcite_app : mis à jour")

subprocess.run([sys.executable, "-m", "app.ingest"], check=True)
print("Initialisation terminée")
