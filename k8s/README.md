# RagCite sur Kubernetes

Déploiement local sur le Kubernetes de Docker Desktop (mode kubeadm). Les mêmes manifestes serviront ensuite à ArgoCD, puis à EKS.

| Fichier | Contenu |
| --- | --- |
| `namespace.yaml` | Espace de noms `ragcite` |
| `db.yaml` | PostgreSQL + pgvector (StatefulSet avec disque persistant) et son Service |
| `init-job.yaml` | Job : schéma, RLS, mot de passe de `ragcite_app`, ingestion des documents |
| `api.yaml` | API FastAPI (2 copies, mise à jour sans coupure) et Service sur le port 8080 |
| `kustomization.yaml` | Point d'entrée : `kubectl apply -k k8s/` |

## 1. Construire l'image

Docker Desktop en mode kubeadm partage les images de Docker : pas besoin de registre en local.

```powershell
docker build -t ragcite:0.1.0 .
```

## 2. Créer les Secrets (jamais dans Git)

```powershell
kubectl create namespace ragcite
$admin = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
$app   = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
kubectl -n ragcite create secret generic ragcite-db --from-literal=admin-password=$admin --from-literal=app-password=$app
```

Facultatif, pour les réponses générées par un LLM (sinon l'API reste en mode extractif) :

```powershell
kubectl -n ragcite create secret generic ragcite-llm --from-literal=api-key=VOTRE_CLE
```

## 3. Déployer

```powershell
kubectl apply -k k8s/
kubectl -n ragcite get pods -w
```

Attendu : `ragcite-db-0` en `Running`, `ragcite-init-xxxxx` en `Completed`, puis deux pods `ragcite-api-xxxxx` en `1/1 Running`.

```powershell
kubectl -n ragcite logs job/ragcite-init
Invoke-RestMethod http://localhost:8080/health
```

L'interface est sur http://localhost:8080.

## 4. Vérifications utiles

```powershell
# Le disque survit à la perte du pod de base : les documents sont toujours là après le redémarrage
kubectl -n ragcite delete pod ragcite-db-0
kubectl -n ragcite get pods -w
kubectl -n ragcite exec ragcite-db-0 -- psql -U ragcite -c "SELECT count(*) FROM chunks;"

# Les pods de l'API supprimés sont recréés automatiquement
kubectl -n ragcite delete pod -l app=ragcite-api --wait=false
kubectl -n ragcite get pods -w
```

## 5. Tout supprimer

```powershell
kubectl delete -k k8s/
kubectl -n ragcite delete pvc --all
kubectl delete namespace ragcite
```

## Choix de conception

- **Deux comptes de base.** Le Job utilise le compte propriétaire ; l'API n'a que `ragcite_app`, en lecture seule et soumis à la RLS.
- **Sondes séparées.** La disponibilité (`/health`) teste la base : si elle tombe, les pods sortent du Service. La vivacité ne teste que le processus, pour éviter des redémarrages en boucle pendant une panne de base.
- **Démarrage lent prévu.** Le modèle d'embeddings se charge au démarrage, d'où une sonde de démarrage qui accorde jusqu'à 2 minutes.
- **Mise à jour sans coupure.** `maxUnavailable: 0` : un nouveau pod doit être prêt avant qu'un ancien s'arrête.
- **Secrets hors de Git.** Ils sont créés à la main pour l'instant. Avec ArgoCD, ils passeront par Sealed Secrets ou External Secrets.
