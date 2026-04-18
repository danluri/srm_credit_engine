# Infrastructure as Code

Production-grade IaC for the SRM Credit Engine stack. Everything required to
stand up the system on AWS is declared in this folder — no click-ops.

```
infra/
├── terraform/           # AWS resources (VPC, EKS, RDS, MSK, ECR, IAM)
│   ├── main.tf          # providers, remote state (S3 + DynamoDB lock)
│   ├── variables.tf     # tunables (region, env, sizes, tags)
│   ├── outputs.tf       # values consumed by k8s layer
│   ├── network.tf       # VPC + 3 AZ public/private subnets
│   ├── eks.tf           # EKS + managed node group
│   ├── rds.tf           # Postgres 16 primary (+ standby in prod)
│   ├── msk.tf           # MSK Kafka cluster (for the EDA roadmap)
│   └── ecr.tf           # container registries
└── k8s/                 # plain manifests (kustomize-friendly)
    ├── namespace.yaml
    ├── backend/         # FastAPI
    ├── ai/              # Flask + LangChain sidecar
    ├── frontend/        # nginx + React
    ├── ingress.yaml     # ALB ingress
    └── README.md
```

## Quick start

```bash
# 1. bootstrap: create the S3 state bucket + DynamoDB lock table (one-off)
cd infra/terraform
terraform init
terraform apply -target=module.bootstrap -var-file=envs/dev.tfvars

# 2. bring up the stack
terraform apply -var-file=envs/dev.tfvars

# 3. grab the kubeconfig and apply the workload
aws eks update-kubeconfig --name srm-credit-dev --region sa-east-1
kubectl apply -k k8s/
```

## Environments

| env  | region      | node size     | RDS       | MSK      |
| ---- | ----------- | ------------- | --------- | -------- |
| dev  | sa-east-1   | t3.medium x2  | db.t4g.micro, single-AZ | 2 brokers |
| stg  | sa-east-1   | t3.large x3   | db.r6g.large, multi-AZ  | 3 brokers |
| prod | sa-east-1   | m6i.xlarge x6 | db.r6g.2xlarge, multi-AZ + read replica | 6 brokers |

Values live in `terraform/envs/{dev,stg,prod}.tfvars`.

## Secrets

Plaintext secrets **never** land in git. The K8s manifests reference
Kubernetes secret names; those secrets are provisioned out-of-band via:

- AWS Secrets Manager + [External Secrets Operator](https://external-secrets.io/)
  (preferred); or
- `kubectl create secret` in a break-glass scenario.

See `k8s/backend/external-secret.yaml` for the ESO template.
