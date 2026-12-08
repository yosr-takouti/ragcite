"""Execute des fichiers SQL sur une base PostgreSQL, avec le compte administrateur ragcite.

Usage : python scripts/run_sql.py ENDPOINT db/schema.sql db/rls.sql
Le mot de passe est demande au clavier (il ne s'affiche pas et n'est pas enregistre).
"""
import getpass
import sys

import psycopg

host, files = sys.argv[1], sys.argv[2:]
password = getpass.getpass("Mot de passe de l'utilisateur ragcite : ")
with psycopg.connect(host=host, port=5432, dbname="ragcite", user="ragcite",
                     password=password, sslmode="require", autocommit=True) as conn:
    for path in files:
        with open(path, encoding="utf-8") as f:
            conn.execute(f.read())
        print(f"{path} : OK")
