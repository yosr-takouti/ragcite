terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.95"
    }
  }
}

provider "aws" {
  region = var.region

  # Étiquettes ajoutées à toutes les ressources : on retrouve et on suit les coûts du projet.
  default_tags {
    tags = {
      Project   = "ragcite"
      ManagedBy = "terraform"
    }
  }
}
