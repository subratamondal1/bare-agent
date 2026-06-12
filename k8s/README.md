# k8s/

Deploy the studio to Kubernetes. The studio Service is the only thing the
Ingress exposes; the Next.js `/backend/*` rewrite proxies API calls to the
internal `bare-agent-api` Service, so the API never needs public ingress.

```bash
# Build + load the images (kind shown; for a real cluster, push to a registry
# and set the image refs in api.yaml / studio.yaml):
docker build -t bare-agent-api:latest .
docker build -t bare-agent-studio:latest apps/studio
kind load docker-image bare-agent-api:latest bare-agent-studio:latest

kubectl apply -f k8s/namespace.yaml
kubectl -n bare-agent create secret generic bare-agent-secrets \
  --from-literal=OPENAI_API_KEY="$OPENAI_API_KEY" --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/api.yaml -f k8s/studio.yaml
kubectl -n bare-agent port-forward svc/bare-agent-studio 3000:3000   # → /studio
```

`api.yaml` includes a CPU HorizontalPodAutoscaler (2→10).

## Ollama from inside the cluster

The API reaches a host-run Ollama via `BARE_AGENT_OLLAMA_BASE_URL`
(`host.docker.internal` on Docker Desktop / kind). For a fully in-cluster
deploy, run Ollama as its own Deployment+Service and point the env at it, or
use frontier models (the keys are in the Secret).

## KEDA scale-to-zero — the worker plane (not in this build)

This deploys the studio's **inline** architecture: each `/api/run` executes
the agent on the API request and streams it over SSE. There is no job queue
here, so there is nothing for KEDA to scale to zero — unlike Argus, whose
KEDA `ScaledObject` scales **searcher worker** pods 0→N on a Redis-list
backlog.

The queue-backed worker plane (ARQ + Redis; the API enqueues a run, workers
process it, KEDA scales workers 0→N→0 on queue depth; events stream back via
Redis pub/sub) is the **founder-spec "runtime plane"** — a deliberate next
build, verified on a real KEDA cluster the way Argus's was, not stubbed here.
