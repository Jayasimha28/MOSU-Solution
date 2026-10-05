# 🐚 MisterShell — Exploration & Architecture

Hands-on notes from exploring [MisterShell](https://mistershell.com), a self-hosted, lightweight platform for privileged access management and infrastructure operations. The goal is to understand the tool and design a recommended architecture for running it on Kubernetes.

**Environment this was tested on:**
- Host: Ubuntu
- Kubernetes cluster: `kind` (cluster name `cka-lab`, v1.35.0, 1 control plane + 2 workers)
- MisterShell image: `mistershell/core:latest`
- Namespace: `mistershell`

## 📁 Folder structure

| Path | Contents |
|---|---|
| [`DOC/01-kind-install/`](DOC/01-kind-install/install.md) | Step-by-step install of MisterShell Core on kind, with verification and gotchas |
| [`DOC/02-architecture/`](DOC/02-architecture/architecture.md) | Components, ports, the four deployment topologies and the draft Kubernetes HA design |
| [`manifests/`](manifests/mistershell.yaml) | Kubernetes manifest (PVC + Deployment + Service) |

## 🚦 Progress

| Milestone | Status |
|---|---|
| M1: Install All-in-One on kind | ✅ Done (2026-10-05) |
| M2: Explore features (SSH resource, sessions, recording) | 📋 Planned |
| M3: Ingress + TLS, remote worker | 📋 Planned |
| M4: HA Cluster prototype (StatefulSet + Postgres + Redis + MinIO) | 📋 Planned |
| M5: Final recommended architecture | 📋 Planned |

## ⚡ Quick start

```bash
kubectl create namespace mistershell
kubectl -n mistershell create secret generic mistershell-secrets \
  --from-literal=db-encryption-key="$(openssl rand -hex 32)" \
  --from-literal=initial-admin-password="$(openssl rand -base64 18 | tr -d '/+=')"
kubectl -n mistershell apply -f manifests/mistershell.yaml
kubectl -n mistershell rollout status deploy/mistershell
kubectl -n mistershell port-forward svc/mistershell 8443:443 2222:2222
# https://localhost:8443  (admin@mistershell.local)
```
