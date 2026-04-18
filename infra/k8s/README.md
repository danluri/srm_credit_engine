# Kubernetes manifests

Plain YAML — apply with `kubectl apply -k .` (kustomize is baked into kubectl).

## Image tags

Images are referenced as `${ECR_*_URL}:${IMAGE_TAG}` so CI can substitute them
via `envsubst`:

```bash
export IMAGE_TAG=v1.0.0
export ECR_BACKEND_URL=$(terraform output -raw ecr_backend_url)
export ECR_AI_URL=$(terraform output -raw ecr_ai_url)
export ECR_FRONTEND_URL=$(terraform output -raw ecr_frontend_url)

envsubst < backend/deployment.yaml | kubectl apply -f -
```

## Secrets

`backend/external-secret.yaml` pulls `SRM_DATABASE_URL` and `SRM_API_KEY`
from AWS Secrets Manager via [External Secrets Operator](https://external-secrets.io).
Install ESO once per cluster (Helm chart) before applying this manifest.

## Probes & resources

- `/health` on the backend is an unauthenticated liveness/readiness probe.
- Requests/limits are conservative — HPA handles burst.
- `PodDisruptionBudget` ensures at least 2 backend pods stay up during
  voluntary disruption (node upgrade, drain).

## Zone spread

`topologySpreadConstraints` with `topology.kubernetes.io/zone` gives you
2 AZ failure tolerance on a 3-AZ node group.
