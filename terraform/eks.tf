module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.37"

  cluster_name    = var.cluster_name
  cluster_version = var.kubernetes_version

  # Point d'accès public pour kubectl depuis le poste local.
  cluster_endpoint_public_access = true
  # Le compte qui lance Terraform devient administrateur du cluster (entrée d'accès EKS).
  enable_cluster_creator_admin_permissions = true

  vpc_id     = module.vpc.vpc_id
  subnet_ids = module.vpc.public_subnets

  cluster_addons = {
    coredns    = { most_recent = true }
    kube-proxy = { most_recent = true }
    vpc-cni = {
      most_recent    = true
      before_compute = true
    }
    # Pilote de disques EBS : nécessaire au StatefulSet PostgreSQL (volume persistant).
    aws-ebs-csi-driver = {
      most_recent              = true
      service_account_role_arn = module.ebs_csi_irsa.iam_role_arn
      # Crée une StorageClass gp3 par défaut : les manifestes k8s/ restent identiques au local.
      configuration_values = jsonencode({
        defaultStorageClass = { enabled = true }
      })
    }
  }

  eks_managed_node_groups = {
    spot = {
      # Kubernetes 1.33 et plus : images Amazon Linux 2023 seulement.
      ami_type       = "AL2023_x86_64_STANDARD"
      capacity_type  = "SPOT"
      instance_types = var.node_instance_types

      min_size     = 1
      max_size     = 2
      desired_size = 1

      disk_size = 30
    }
  }
}

# IRSA : le pilote EBS obtient des identifiants AWS temporaires (STS AssumeRoleWithWebIdentity)
# par son compte de service Kubernetes, sans clé d'accès stockée dans le cluster.
module "ebs_csi_irsa" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role-for-service-accounts-eks"
  version = "~> 5.55"

  role_name             = "${var.cluster_name}-ebs-csi"
  attach_ebs_csi_policy = true

  oidc_providers = {
    main = {
      provider_arn               = module.eks.oidc_provider_arn
      namespace_service_accounts = ["kube-system:ebs-csi-controller-sa"]
    }
  }
}
