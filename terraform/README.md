# RagCite sur EKS avec Terraform

Infrastructure AWS décrite en code : réseau, cluster EKS, nœuds Spot, pilote de disques EBS et registre ECR. Les manifestes Kubernetes sont les mêmes qu'en local (`k8s/`) ; la variante `deploy/eks/` ne change que l'image et le type de Service.

| Fichier | Contenu |
| --- | --- |
| `vpc.tf` | VPC sur 2 zones, sous-réseaux publics, sans passerelle NAT |
| `eks.tf` | Cluster EKS, nœuds Spot (t3.medium ou t3a.medium), modules complémentaires, pilote EBS avec IRSA |
| `ecr.tf` | Registre d'images avec analyse de vulnérabilités et rétention des 5 dernières images |
| `outputs.tf` | Région, nom du cluster, adresse ECR, commande kubectl |

## Coût

Environ 0,15 $ US par heure tant que le cluster existe : plan de contrôle EKS (0,10 $ US), deux nœuds Spot, adresses IPv4 publiques et disques. On détruit tout à la fin de chaque séance.

Choix FinOps :
- nœuds **Spot**, avec deux types d'instances acceptés pour limiter les manques de capacité ;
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

## 4. Tout détruire (à chaque fin de séance)

```powershell
kubectl delete -k deploy/eks/
kubectl -n ragcite delete pvc --all
cd terraform
terraform destroy
```

Supprimer d'abord les ressources Kubernetes libère les disques EBS créés par le cluster : Terraform ne les connaît pas et ne pourrait pas les supprimer seul.

## Sécurité

- **IRSA** : le pilote EBS reçoit des identifiants temporaires par STS (`AssumeRoleWithWebIdentity`), limités à son compte de service. Aucune clé d'accès AWS n'est stockée dans le cluster.
- **Accès au cluster** : le compte qui lance Terraform devient administrateur par une entrée d'accès EKS.
- **État Terraform** local et exclu de Git (`.gitignore`). En équipe, il irait dans S3 avec verrouillage.
