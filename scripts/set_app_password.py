"""Change le mot de passe du compte applicatif ragcite_app (celui de l'API, soumis a la RLS).

Usage : python scripts/set_app_password.py ENDPOINT
Les deux mots de passe sont demandes au clavier (ils ne s'affichent pas et ne sont pas enregistres).
"""
import getpass
import sys

import psycopg
from psycopg import sql

host = sys.argv[1]
admin_password = getpass.getpass("Mot de passe de l'utilisateur ragcite (maitre) : ")
new_password = getpass.getpass("Nouveau mot de passe pour ragcite_app : ")
if new_password != getpass.getpass("Confirmez le nouveau mot de passe : "):
    sys.exit("Les deux mots de passe ne correspondent pas. Rien n'a ete change.")
if not new_password.isalnum() or len(new_password) < 12:
    sys.exit("Utilisez au moins 12 caracteres, lettres et chiffres seulement. Rien n'a ete change.")

with psycopg.connect(host=host, port=5432, dbname="ragcite", user="ragcite",
                     password=admin_password, sslmode="require", autocommit=True) as conn:
    conn.execute(sql.SQL("ALTER ROLE ragcite_app PASSWORD {}").format(sql.Literal(new_password)))
print("ALTER ROLE : mot de passe d'ragcite_app change.")
