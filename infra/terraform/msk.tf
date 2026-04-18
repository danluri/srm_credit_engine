# MSK (Kafka) cluster — reserved for the EDA roadmap. Broker count defaults
# to 0 so the resource is only provisioned when the EDA workstream starts.

resource "aws_security_group" "msk" {
  count       = var.msk_broker_count > 0 ? 1 : 0
  name        = "srm-credit-${var.environment}-msk"
  description = "Ingress from EKS nodes to MSK"
  vpc_id      = module.vpc.vpc_id

  ingress {
    description     = "Kafka from EKS nodes"
    from_port       = 9092
    to_port         = 9094
    protocol        = "tcp"
    security_groups = [module.eks.node_security_group_id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_msk_cluster" "kafka" {
  count                  = var.msk_broker_count > 0 ? 1 : 0
  cluster_name           = "srm-credit-${var.environment}"
  kafka_version          = "3.6.0"
  number_of_broker_nodes = var.msk_broker_count

  broker_node_group_info {
    instance_type   = var.msk_broker_instance_type
    client_subnets  = module.vpc.private_subnets
    security_groups = [aws_security_group.msk[0].id]

    storage_info {
      ebs_storage_info {
        volume_size = 100
      }
    }
  }

  encryption_info {
    encryption_in_transit {
      client_broker = "TLS"
      in_cluster    = true
    }
  }

  client_authentication {
    sasl {
      iam = true
    }
  }
}
