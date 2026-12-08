# RagCite sur EKS avec Terraform

Infrastructure AWS décrite en code : réseau, cluster EKS, nœuds Spot, pilote de disques EBS et registre ECR. Les manifestes Kubernetes sont les mêmes qu'en local (`k8s/`) ; la variante `deploy/eks/` ne change que l'image et le type de Service.

| Fichier | Contenu |
| --- | --- |
| `vpc.tf` | VPC sur 2 zones, sous-réseaux publics, sans passerelle NAT |
| `eks.tf` | Cluster EKS, un nœud Spot (m7i-flex.large ou c7i-flex.large), modules complémentaires, pilote EBS avec IRSA |
| `ecr.tf` | Registre d'images avec analyse de vulnérabilités et rétention des 5 dernières images |
| `outputs.tf` | Région, nom du cluster, adresse ECR, commande kubectl |

## Coût

Environ 0,15 $ US par heure tant que le cluster existe : plan de contrôle EKS (0,10 $ US), un nœud Spot, adresse IPv4 publique, disques et clé KMS (chiffrement des Secrets). On détruit tout à la fin de chaque séance.

Choix FinOps :
- un seul nœud **Spot**, avec deux types d'instances acceptés pour limiter les manques de capacité ;
- types d'instances **éligibles à l'offre gratuite** : le compte est sur le plan gratuit d'AWS, qui refuse les autres types ;
- **pas de passerelle NAT** (environ 33 $ US par mois) : les nœuds sont dans des sous-réseaux publics, acceptable pour un laboratoire seulement ;
- **pas d'équilibreur de charge** : le Service passe en ClusterIP sur EKS, accès par `kubectl port-forward` ;
- version de Kubernetes en **support standard** (0,10 $ US par heure, contre 0,60 $ US en support étendu) ;
- registre ECR qui ne garde que 5 images.

## 1. Créer l'infrastructure

```powershell
cd terraform
terraform init
terraform plan -out ragcite.tfplan
terraform apply ragcite.tfplan
```

La création prend environ 15 minutes. Ensuite :

```powershell
terraform output
aws eks update-kubeconfig --region us-east-2 --name ragcite
kubectl get nodes
```

## 2. Envoyer l'image dans ECR

```powershell
$ecr = terraform output -raw ecr_repository_url
aws ecr get-login-password --region us-east-2 | docker login --username AWS --password-stdin $ecr.Split('/')[0]
docker tag ragcite:0.1.1 "${ecr}:0.1.1"
docker push "${ecr}:0.1.1"
cd ..
(Get-Content deploy/eks/kustomization.yaml) -replace 'ECR_URL_A_REMPLACER', $ecr | Set-Content deploy/eks/kustomization.yaml
```

Le registre est immuable : une étiquette déjà envoyée (`0.1.1`) ne peut pas être remplacée. Pour une nouvelle version, construisez `0.1.2`.

## 3. Déployer RagCite

```powershell
kubectl create namespace ragcite
$admin = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
$app   = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
kubectl -n ragcite create secret generic ragcite-db --from-literal=admin-password=$admin --from-literal=app-password=$app
kubectl apply -k deploy/eks/
kubectl -n ragcite get pods -w
```

Accès :

```powershell
kubectl -n ragcite port-forward svc/ragcite-api 8081:8080
```

Puis http://localhost:8081.

## Incidents rencontrés au premier déploiement

- **Identifiants expirés pendant l'apply.** Les identifiants exportés de `aws login` expirent en quelques minutes ; la création du cluster en dure dix. Correctif : un profil `credential_process` qui renouvelle les identifiants à chaque appel, puis `terraform untaint` pour garder le cluster déjà créé par AWS.

```powershell
aws configure set credential_process "aws configure export-credentials --profile default --format process" --profile ragcite-tf
aws configure set region us-east-2 --profile ragcite-tf
$env:AWS_PROFILE = "ragcite-tf"
```

- **Nœuds jamais créés (20 minutes en `CREATING`).** Le statut EKS ne montrait aucune erreur ; la cause était dans les activités de l'Auto Scaling Group : types t3.medium refusés par l'offre gratuite. Diagnostic :

```powershell
aws autoscaling describe-scaling-activities --max-items 3 --query "Activities[].{statut:StatusCode,message:StatusMessage}"
aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true --query "InstanceTypes[].[InstanceType,MemoryInfo.SizeInMiB]" --output table
```

- **Mémoire insuffisante.** En Spot, AWS a lancé le type de secours (c7i-flex.large, 3,2 Go disponibles pour les pods). La variante `deploy/eks/` ramène l'API à 2 copies.
- **Mise à jour bloquée.** Avec `maxUnavailable: 0`, les anciens pods en erreur gardaient leur mémoire réservée et empêchaient les nouveaux de démarrer. Correctif : supprimer l'ancien ReplicaSet, qui ne servait aucun trafic.

## 4. Tout détruire (à chaque fin de séance)

```powershell
kubectl delete -k deploy/eks/
kubectl -n ragcite delete pvc --all
cd terraform
terraform destroy
```

Supprimer d'abord les ressources Kubernetes libère les disques EBS créés par le cluster : Terraform ne les connaît pas et ne pourrait pas les supprimer seul.

## Sécurité

- **Chiffrement** : les Secrets Kubernetes sont chiffrés par une clé KMS dédiée au cluster.
- **IRSA** : le pilote EBS reçoit des identifiants temporaires par STS (`AssumeRoleWithWebIdentity`), limités à son compte de service. Aucune clé d'accès AWS n'est stockée dans le cluster.
- **Accès au cluster** : le compte qui lance Terraform devient administrateur par une entrée d'accès EKS.
- **État Terraform** local et exclu de Git (`.gitignore`). En équipe, il irait dans S3 avec verrouillage.