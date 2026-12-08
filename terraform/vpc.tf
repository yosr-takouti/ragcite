data "aws_availability_zones" "available" {
  state = "available"
}

# Réseau minimal pour un laboratoire : sous-réseaux publics seulement, sans passerelle NAT.
# Choix FinOps : une passerelle NAT coûte environ 33 $ US par mois, même sans trafic.
# En production, les nœuds iraient dans des sous-réseaux privés derrière une NAT.
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 5.21"

  name = var.cluster_name
  cidr = "10.0.0.0/16"

  azs            = slice(data.aws_availability_zones.available.names, 0, 2)
  public_subnets = ["10.0.0.0/20", "10.0.16.0/20"]

  map_public_ip_on_launch = true
  enable_nat_gateway      = false

  # Permet à Kubernetes de créer des équilibreurs de charge publics dans ces sous-réseaux.
  public_subnet_tags = {
    "kubernetes.io/role/elb" = 1
  }
}
