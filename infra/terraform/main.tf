terraform {
  required_version = ">= 1.6"

  required_providers {
    aws        = { source = "hashicorp/aws", version = "~> 5.60" }
    kubernetes = { source = "hashicorp/kubernetes", version = "~> 2.30" }
    helm       = { source = "hashicorp/helm", version = "~> 2.14" }
  }

  # Remote state — bucket + lock table are bootstrapped separately.
  backend "s3" {
    bucket         = "srm-tfstate"
    key            = "credit-engine/terraform.tfstate"
    region         = "sa-east-1"
    dynamodb_table = "srm-tfstate-lock"
    encrypt        = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = "srm-credit-engine"
      Environment = var.environment
      ManagedBy   = "terraform"
      Owner       = "platform-engineering"
    }
  }
}
