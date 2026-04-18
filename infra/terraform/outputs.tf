output "eks_cluster_name" {
  value       = module.eks.cluster_name
  description = "Pass to: aws eks update-kubeconfig --name <this>"
}

output "eks_cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "db_endpoint" {
  value       = aws_db_instance.postgres.address
  description = "Plug into SRM_DATABASE_URL"
  sensitive   = false
}

output "db_password_secret_arn" {
  value       = aws_secretsmanager_secret.db_password.arn
  description = "Consumed by External Secrets Operator"
  sensitive   = true
}

output "ecr_backend_url" { value = aws_ecr_repository.backend.repository_url }
output "ecr_ai_url"      { value = aws_ecr_repository.ai.repository_url }
output "ecr_frontend_url"{ value = aws_ecr_repository.frontend.repository_url }

output "msk_bootstrap_brokers_sasl_iam" {
  value       = var.msk_broker_count > 0 ? aws_msk_cluster.kafka[0].bootstrap_brokers_sasl_iam : ""
  description = "Used by event producers/consumers"
}
