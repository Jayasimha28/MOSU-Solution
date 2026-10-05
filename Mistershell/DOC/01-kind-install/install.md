# 🚀 01 — Install MisterShell on Kubernetes (kind)

Deploys MisterShell Core as a single All-in-One pod in the existing `cka-lab` kind cluster.

| Item | Value |
|---|---|
| 📅 Date | 2026-10-05 |
| ☸️ Cluster | `kind-cka-lab` (1 control plane + 2 workers, Kubernetes v1.35.0) |
| 📦 Image | `mistershell/core:latest` |
| 🗂️ Namespace | `mistershell` |
| 💾 Storage | `standard` StorageClass (`rancher.io/local-path`), 5Gi RWO |
| 📄 Manifest | [`../../manifests/mistershell.yaml`](../../manifests/mistershell.yaml) |

---

## ✅ Prerequisites

- A running Kubernetes cluster with a default StorageClass
- `kubectl` pointed at that cluster
- `openssl` to generate the encryption key

```bash
kubectl config use-context kind-cka-lab
kubectl get nodes
kubectl get sc
```

> ℹ️ MisterShell has **no Helm chart**. Install it with the raw manifest from the [Get Started page](https://mistershell.com/get-started).

---

## 🛠️ Step 1 — Namespace and Secret

```bash
kubectl create namespace mistershell

kubectl -n mistershell create secret generic mistershell-secrets \
  --from-literal=db-encryption-key="$(openssl rand -hex 32)" \
  --from-literal=initial-admin-password="$(openssl rand -base64 18 | tr -d '/+=')"
```

| Key | Purpose |
|---|---|
| `db-encryption-key` | Becomes `DB_ENCRYPTION_KEY`, which encrypts stored secrets. **If you lose it, the stored credentials can't be recovered.** Back it up. |
| `initial-admin-password` | Becomes `INITIAL_ADMIN_PASSWORD`, which sets the admin password on first boot |

> ⚠️ The Secret is created by hand and is **not** committed to Git.

---

## 🛠️ Step 2 — Apply the manifest

```bash
kubectl -n mistershell apply -f ../../manifests/mistershell.yaml
```

This creates:

- `PersistentVolumeClaim/mistershell-data`, mounted at `/data`
- `Deployment/mistershell`: 1 replica, `Recreate` strategy
- `Service/mistershell` (ClusterIP): ports 443, 80 and 2222

### Changes from the official manifest

| Change | Reason |
|---|---|
| Dedicated `mistershell` namespace | Keeps it apart from the CKA workloads. Clean up with one command. |
| Added `INITIAL_ADMIN_PASSWORD` | Removes the need to run `msh -y reset admin-user` after install |
| `securityContext.appArmorProfile: Unconfined` instead of the annotation | The AppArmor annotation is deprecated since Kubernetes 1.30 |
| Added Service port `2222` (SSH gateway) | Listed in the docs but missing from the sample manifest |
| Declared the PVC in the manifest | The official page assumes you create it yourself |

> 💡 `SYS_ADMIN` and `Unconfined` AppArmor are **only** needed for web-application sessions, which run a headless Chrome sandbox. If you only use SSH and RDP, remove them for a tighter security posture.

---

## 🔍 Step 3 — Verify the rollout

```bash
kubectl -n mistershell rollout status deploy/mistershell --timeout=420s
kubectl -n mistershell get pods,pvc,svc -o wide
kubectl -n mistershell logs deploy/mistershell --tail=30
```

On first start the pod pulls the image and initialises its embedded services. That took about 80s on cka-lab. Startup order in the logs:

```text
=== MisterShell Core Starting ===
→ Initializing PostgreSQL (UTF-8)...          # embedded DB in /data/db
✓ NATS ready                                   # JetStream in /data/nats/jetstream
→ No TLS certificate found, generating self-signed bootstrap cert...
✓ Nginx ready on port 80 (plain HTTP) and 443 (TLS)
✓ iperf3 server listening on port 5201
→ Starting API...
=== MisterShell Ready ===
```

---

## 🌐 Step 4 — Access the UI

```bash
kubectl -n mistershell port-forward svc/mistershell 8443:443 2222:2222
```

| Field | Value |
|---|---|
| URL | https://localhost:8443 (accept the self-signed certificate) |
| Email | `admin@mistershell.local` |
| Password | Read it from the Secret (see below) |

```bash
kubectl -n mistershell get secret mistershell-secrets \
  -o jsonpath='{.data.initial-admin-password}' | base64 -d; echo
```

Check that the UI answers:

```bash
curl -sk -o /dev/null -w '%{http_code}\n' https://localhost:8443/   # expect 200
```

Lost the password? Reset it:

```bash
kubectl -n mistershell exec -it deploy/mistershell -- msh -y reset admin-user
```

---

## 🧯 Gotchas

| Issue | Fix |
|---|---|
| `port-forward` stops when the terminal or session closes | Run it again, or expose the Service through an Ingress (see the architecture doc) |
| Rolling update fails with a Multi-Attach error on the PVC | Keep `strategy: Recreate`. The RWO volume can only attach to one node at a time. |
| Browser warns about the certificate | Expected. Core generates a self-signed cert (`CN=localhost`) on first start. For production, terminate TLS at the Ingress. |

---

## 🧹 Cleanup

```bash
kubectl delete namespace mistershell
```

Deleting the namespace removes the PVC. Because the local-path reclaim policy is `Delete`, **all MisterShell data is lost**.

---

## ⏭️ Next steps

- [ ] Log in and add a first SSH resource
- [ ] Open a browser SSH session and check session recording
- [ ] Expose through an Ingress with TLS
- [ ] Deploy a remote `mistershell/worker`
- [ ] Prototype the HA topology (see [`../02-architecture/architecture.md`](../02-architecture/architecture.md))
