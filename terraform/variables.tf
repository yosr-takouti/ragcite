variable "region" {
  description = "Région AWS"
  type        = string
  default     = "us-east-2"
}

variable "cluster_name" {
  description = "Nom du cluster EKS"
  type        = string
  default     = "ragcite"
}

variable "kubernetes_version" {
  description = "Version de Kubernetes : rester en support standard (0,10 $ US par heure) et non étendu (0,60 $ US)"
  type        = string
  default     = "1.36"
}

variable "node_instance_types" {
  description = "Types d'instances Spot acceptés (plusieurs types : moins de risque de manquer de capacité)"
  type        = list(string)
  default     = ["m7i-flex.large", "c7i-flex.large"]
}
