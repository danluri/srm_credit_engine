variable "region" {
  description = "AWS region for the stack."
  type        = string
  default     = "sa-east-1"
}

variable "environment" {
  description = "Deployment environment: dev | stg | prod."
  type        = string

  validation {
    condition     = contains(["dev", "stg", "prod"], var.environment)
    error_message = "environment must be one of dev, stg, prod."
  }
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.40.0.0/16"
}

variable "eks_version" {
  description = "EKS control-plane version."
  type        = string
  default     = "1.30"
}

variable "eks_node_instance_types" {
  description = "Instance types for the managed node group."
  type        = list(string)
  default     = ["t3.medium"]
}

variable "eks_node_desired_size" {
  description = "Desired size of the managed node group."
  type        = number
  default     = 2
}

variable "eks_node_max_size" {
  description = "Max size of the managed node group (HPA-driven scale-out headroom)."
  type        = number
  default     = 6
}

variable "rds_instance_class" {
  description = "RDS Postgres instance class."
  type        = string
  default     = "db.t4g.micro"
}

variable "rds_allocated_storage" {
  description = "Allocated storage (GB)."
  type        = number
  default     = 20
}

variable "rds_multi_az" {
  description = "Whether to enable multi-AZ standby (prod-only)."
  type        = bool
  default     = false
}

variable "msk_broker_count" {
  description = "Number of Kafka brokers (EDA roadmap — can be 0 to skip)."
  type        = number
  default     = 0
}

variable "msk_broker_instance_type" {
  description = "MSK broker instance type."
  type        = string
  default     = "kafka.t3.small"
}
