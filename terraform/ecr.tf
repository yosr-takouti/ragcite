resource "aws_ecr_repository" "ragcite" {
  name                 = "ragcite"
  image_tag_mutability = "IMMUTABLE" # une version publiée ne peut plus être remplacée
  force_delete         = true        # terraform destroy supprime aussi les images

  image_scanning_configuration {
    scan_on_push = true # analyse de vulnérabilités à chaque envoi
  }
}

# FinOps : ne garder que les 5 dernières images.
resource "aws_ecr_lifecycle_policy" "ragcite" {
  repository = aws_ecr_repository.ragcite.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Garder les 5 dernieres images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 5
      }
      action = { type = "expire" }
    }]
  })
}
