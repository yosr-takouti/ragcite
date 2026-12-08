# RagCite sur Kubernetes

Déploiement local sur le Kubernetes de Docker Desktop (mode kubeadm). Les mêmes manifestes serviront ensuite à ArgoCD, puis à EKS.

| Fichier | Contenu |
| --- | --- |
| `namespace.yaml` | Espace de noms `ragcite` |
| `db.yaml` | PostgreSQL + pgvector (StatefulSet avec disque persistant) et son Service |
| `init-job.yaml` | Job : schéma, RLS, mot de passe de `ragcite_app`, ingestion des documents |
| `api.yaml` | API FastAPI (3 copies, mise à jour sans coupure) et Service sur le port 8080 |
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

Si ArgoCD gère l'application (section suivante), supprimez d'abord l'Application : sinon ArgoCD recrée aussitôt ce que vous effacez.

```powershell
kubectl -n argocd delete application ragcite   # seulement si ArgoCD est installé
kubectl delete -k k8s/
kubectl -n ragcite delete pvc --all
kubectl delete namespace ragcite
```

## 6. Déploiement GitOps avec ArgoCD

Une fois ArgoCD en place, le dépôt GitHub devient la seule référence : on ne lance plus `kubectl apply`. Un commit dans `k8s/` est appliqué au cluster, et un changement fait à la main avec `kubectl` est annulé.

**Installer ArgoCD** (option `--server-side` obligatoire : certaines définitions dépassent la taille acceptée par un `apply` classique)

```powershell
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl -n argocd rollout status deployment/argocd-server
```

**Brancher RagCite** (une seule fois ; les Secrets de l'étape 2 doivent déjà exister)

```powershell
kubectl apply -f argocd/ragcite-app.yaml
kubectl -n argocd get application ragcite -w     # attendu : Synced et Healthy
```

L'Application (`argocd/ragcite-app.yaml`) surveille le dossier `k8s/` de la branche `main`, avec synchronisation automatique, suppression des ressources retirées de Git (`prune`) et correction des changements manuels (`selfHeal`).

**Ouvrir l'interface** (le port 8080 est déjà pris par RagCite)

```powershell
kubectl port-forward svc/argocd-server -n argocd 8443:443
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}")))
```

Puis https://localhost:8443, utilisateur `admin`.

**Forcer la lecture de Git** (sinon ArgoCD vérifie toutes les 3 minutes)

```powershell
kubectl -n argocd annotate application ragcite argocd.argoproj.io/refresh=hard --overwrite
```

### Réseau IPv6 seulement

Sur un réseau sans IPv4 (NAT64), les pods n'ont que de l'IPv4 et ne joignent pas GitHub : l'Application reste en `Unknown` avec l'erreur `context deadline exceeded`. Diagnostic :

```powershell
curl.exe -4 -s -o NUL -w "IPv4: %{http_code}`n" --max-time 10 https://github.com   # 000 : pas d'IPv4
kubectl run nettest -n argocd --rm -i --restart=Never --image=curlimages/curl -- curl -s -o /dev/null -w "%{http_code}\n" --max-time 15 https://github.com
```

Correctif : faire passer le repo-server par le proxy intégré à Docker Desktop, qui sort par la connexion de Windows.

```powershell
kubectl -n argocd set env deployment/argocd-repo-server HTTPS_PROXY=http://http.docker.internal:3128 HTTP_PROXY=http://http.docker.internal:3128 NO_PROXY="argocd-repo-server,argocd-redis,argocd-server,argocd-dex-server,argocd-applicationset-controller,.svc,.cluster.local,10.0.0.0/8,127.0.0.1,localhost"
```

Ce réglage est fait dans le cluster, pas dans Git : il est perdu si ArgoCD est réinstallé. Il n'est pas nécessaire sur un réseau avec IPv4, ni sur EKS.

### Vérifier que le GitOps fonctionne

```powershell
# Changement par Git : modifier replicas dans k8s/api.yaml, commit, push, puis
kubectl -n ragcite get pods            # le nombre de pods suit Git

# Correction automatique : un changement manuel est annulé en quelques secondes
kubectl -n ragcite scale deployment ragcite-api --replicas=5
kubectl -n ragcite get pods -w         # les pods en trop passent en Terminating
```

## Choix de conception

- **Deux comptes de base.** Le Job utilise le compte propriétaire ; l'API n'a que `ragcite_app`, en lecture seule et soumis à la RLS.
- **Sondes séparées.** La disponibilité (`/health`) teste la base : si elle tombe, les pods sortent du Service. La vivacité ne teste que le processus, pour éviter des redémarrages en boucle pendant une panne de base.
- **Démarrage lent prévu.** Le modèle d'embeddings se charge au démarrage, d'où une sonde de démarrage qui accorde jusqu'à 2 minutes.
- **Mise à jour sans coupure.** `maxUnavailable: 0` : un nouveau pod doit être prêt avant qu'un ancien s'arrête.
- **Secrets hors de Git.** Ils sont créés à la main, et ArgoCD ne les gère pas. Prochaine étape : Sealed Secrets, ou External Secrets avec AWS Secrets Manager sur EKS.
- **Job sans expiration.** Le Job d'initialisation n'a pas de `ttlSecondsAfterFinished` : s'il était supprimé après une heure, ArgoCD le verrait manquant et le relancerait sans cesse.
- **Fausse différence ignorée.** Kubernetes complète le modèle de disque du StatefulSet ; l'Application ArgoCD ignore ce champ (`ignoreDifferences`) pour éviter un `OutOfSync` permanent.
