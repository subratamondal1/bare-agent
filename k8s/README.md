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

## Two architectures: inline and the queue worker plane

The API runs agents one of two ways, chosen by `BARE_AGENT_USE_QUEUE`:

- **Inline (default).** Each `/api/run` executes the agent chain on the request
  goroutine and streams it over SSE. `api.yaml` + `studio.yaml` is the whole
  deploy; the CPU HPA handles load. Simple, no Redis.
- **Queue worker plane (`USE_QUEUE=true`).** The API LPUSHes the run onto a
  Redis list and relays results from pub/sub; a pool of worker pods BRPOP the
  queue and run the chain. KEDA scales the workers **0→N→0** on queue depth —
  genuine scale-to-zero, the same shape as Argus's searcher fan-out.

```bash
# On top of the inline deploy above, add Redis + the KEDA-scaled workers:
docker build -t bare-agent-api:latest .            # workers reuse the API image
kind load docker-image bare-agent-api:latest
kubectl apply -f k8s/redis.yaml -f k8s/worker.yaml
kubectl -n bare-agent set env deploy/bare-agent-api BARE_AGENT_USE_QUEUE=true

# Watch KEDA lift the workers from zero as runs arrive, then drain back:
kubectl -n bare-agent get scaledobject,deploy/bare-agent-worker -w
```

`worker.yaml` requires the **KEDA operator** in the cluster
(`helm install keda kedacore/keda -n keda --create-namespace`); without it the
`ScaledObject` is inert and the worker stays at its seed replica count.

**Why KEDA can read the queue directly.** Argus's queue is arq's Redis *sorted
set*, so its `ScaledObject` watches a side-marker *list* (KEDA's `redis` scaler
measures `LLEN`, which errors on a zset). bare-agent's queue is already a plain
Redis list, so the scaler points straight at `bare-agent:runs:pending` — no
side list. KEDA scales on **backlog**: steady load that workers keep up with
keeps `LLEN≈0` at `minReplicaCount`; a burst grows the list and lifts replicas;
`cooldownPeriod` of idle returns it to zero.

Locally, `make queue-up` runs the same two-plane stack in Docker (api + studio +
redis + worker) so you can exercise the queue path before touching a cluster.

## Ollama from inside the cluster

The API reaches a host-run Ollama via `BARE_AGENT_OLLAMA_BASE_URL`
(`host.docker.internal` on Docker Desktop / kind). For a fully in-cluster
deploy, run Ollama as its own Deployment+Service and point the env at it, or
use frontier models (the keys are in the Secret).

## Verified vs. needs-a-cluster

The queue path itself is covered end-to-end by `tests/test_queue.py` against an
in-process fakeredis (enqueue → BRPOP → run → pub/sub → SSE relay), and
`make queue-up` runs the real four-container stack. The one thing that needs a
live cluster is KEDA's actual **0→N→0 reconcile** — the `ScaledObject` and
`worker.yaml` are written to the same spec Argus's were verified against
(pollingInterval, activation, cooldown), but the scale event only fires where a
KEDA operator is running.
