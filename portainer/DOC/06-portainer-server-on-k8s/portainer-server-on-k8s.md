# Portainer Server on Kubernetes — kind + Helm

Running the **Portainer BE server** inside Kubernetes instead of as a Docker container: install it with the official Helm chart, upgrade it with `helm upgrade`, and back up its PVC.

> Scope: Portainer **server** running in-cluster, managing the cluster it runs in (`localMgmt`). Edge / agents are out of scope for this lab.

## 🧭 Context

| Item | Value |
|---|---|
| Date | 2026-11-28 |
| Cluster | kind `portainer-lab`: 1 control-plane + 1 worker, node image `v1.35.0` |
| Install method | Helm chart `portainer/portainer` **245.4.0** (app 2.45.4) |
| Final version | **3.1.0 STS** (via `helm upgrade` with an image tag override) |
| Namespace / release | `portainer` / `portainer` |
| Storage | PVC `portainer` (1Gi) on kind's default `standard` StorageClass (local-path) |
| Access | `https://portainer.test:30779` (NodePort + kind port mapping + `/etc/hosts`) |
| Lab files | [`portainer-k8s-lab/`](../../portainer-k8s-lab/) |

### Why a dedicated kind cluster?

| Option | Verdict |
|---|---|
| Existing `cka-lab` | ❌ Gets deliberately broken during CKA troubleshooting drills, which would take Portainer down with it |
| **Dedicated kind cluster** | ✅ Same upstream kubeadm K8s as the exam, isolated, ~1 min to create |
| KubeSolo | ❌ for this: single-node edge distro (no etcd, no multi-node scheduling), installs on the host OS. Better as a future **edge environment managed by** Portainer |

### How traffic reaches Portainer

```mermaid
flowchart LR
    B[Browser<br/>portainer.test:30779] -->|/etc/hosts → 127.0.0.1| H[Host port 30779]
    H -->|kind extraPortMappings| CP[control-plane node<br/>NodePort 30779]
    CP -->|kube-proxy| SVC[Service portainer<br/>9443]
    SVC --> POD[Portainer pod<br/>on worker]
    POD --> PVC[(PVC portainer<br/>/data)]
```

### Docker → Kubernetes mapping

| Docker standalone | Kubernetes (this lab) |
|---|---|
| `-v portainer_data:/data` | PVC `portainer`, provisioned by local-path |
| `-p 9443:9443` | NodePort `30779` + kind `extraPortMappings` |
| `--restart=always` | Deployment controller |
| `docker stop` | `kubectl scale --replicas=0` |
| `docker run ... portainer-ee:<tag>` | `helm upgrade` with `enterpriseEdition.image.tag` |
| `-v /var/run/docker.sock` | ServiceAccount `portainer-sa-clusteradmin` bound to `cluster-admin` |
| `docker run --rm -v portainer_data:/data alpine tar ...` | helper pod `pvc-backup` + `kubectl exec ... tar` |

---

## 📁 Lab files

| File | Purpose |
|---|---|
| `kind-config.yaml` | Cluster definition: maps host ports 30779 (HTTPS) and 30776 (Edge) on `127.0.0.1` only |
| `portainer-values.yaml` | Helm overrides: BE edition, image tag, NodePorts, `tls.force`, 1Gi PVC |
| `pvc-backup-pod.yaml` | Throwaway pod that mounts the PVC read-only for backups |
| `.gitignore` | Keeps `backups/` and `*.tgz` out of git |

Run every command from `portainer-k8s-lab/`.

---

## 1️⃣ Create the kind cluster

```bash
kind create cluster --config kind-config.yaml
kubectl config current-context        # kind-portainer-lab
kubectl get nodes                     # 2 nodes Ready
kubectl get storageclass              # standard (default) — local-path, WaitForFirstConsumer
```

- **`extraPortMappings`**: kind nodes are Docker containers, so a NodePort isn't reachable from the host without them. They can **only be set when the cluster is created**.
- **`listenAddress: 127.0.0.1`**: reachable from this laptop only, not from the LAN.
- The mappings are only on the control-plane. A NodePort answers on **every** node, and kube-proxy forwards to the pod wherever it runs.

> ⚠️ `kind create` switches your kubectl context. Use `kubectl config use-context kind-cka-lab` before going back to CKA work.

---

## 2️⃣ Install Portainer with Helm

```bash
helm repo add portainer https://portainer.github.io/k8s/
helm repo update
helm search repo portainer --versions | head -5

helm install portainer portainer/portainer \
  --namespace portainer --create-namespace \
  --values portainer-values.yaml
```

Verify:

```bash
kubectl -n portainer get pods,svc,pvc
kubectl get clusterrolebinding | grep portainer
helm list -n portainer
```

What to notice:
- The **PVC is `Pending` briefly**. `WaitForFirstConsumer` means the volume isn't created until the pod is scheduled. Then it becomes `Bound`, and the PV is **pinned to the node** the pod landed on.
- The chart binds its ServiceAccount to **`cluster-admin`**. `localMgmt: true` means Portainer manages the cluster it runs in, which needs full rights.
- The Deployment uses **`strategy: Recreate`**, so the old pod stops before the new one starts. Two Portainers must never open the same `portainer.db`, and the PVC is `ReadWriteOnce` anyway.

---

## 3️⃣ First-run setup

### Setup token
Recent Portainer versions require a **one-time setup token** on the first-run screen. It's printed in the server log:

```bash
kubectl -n portainer logs deploy/portainer | grep -A2 setup_token
```

- **Why:** before this, whoever reached a fresh instance first could create the admin account and take over its cluster-admin ServiceAccount. Now only someone with RBAC access to `pods/log` in the `portainer` namespace can finish setup.
- The setup screen **times out after a few minutes**. If it does, `kubectl -n portainer rollout restart deploy/portainer` and read the **new** token from the logs.
- The admin password must be **at least 12 characters**.

### License
- A BE license key can be copied from an existing instance: **Settings → Licenses → copy icon** in the *Actions* column.
- ⚠️ On that page, don't click **Remove** while a row is ticked. That deletes the license from the source instance.
- Licenses are counted **per node**. This lab adds 2 (control-plane + worker).
- 🔒 Never store the key in the repo. Paste it straight into the UI.

### Edge Compute
**Skipped.** It's only needed for environments Portainer can't reach directly (remote or NAT'd sites, where agents dial in over the tunnel on 30776). You can enable it later under **Settings → Edge Compute**.

---

## 4️⃣ Upgrade 2.45.4 → 3.1.0 with Helm

On 2026-11-28 the Helm repo only had **2.45.x charts** (latest `245.4.0`). The upgrade keeps that chart and **overrides the image tag**.

### Step 1: back up the PVC (Portainer stopped)

```bash
kubectl -n portainer scale deploy/portainer --replicas=0
kubectl -n portainer get pods                       # wait until the portainer pod is gone

kubectl apply -f pvc-backup-pod.yaml
kubectl -n portainer wait --for=condition=Ready pod/pvc-backup --timeout=60s

mkdir -p backups
kubectl -n portainer exec pvc-backup -- tar czf - -C /data . > backups/k8s-portainer_data-2.45.4.tgz
tar tzvf backups/k8s-portainer_data-2.45.4.tgz | grep portainer.db

kubectl delete -f pvc-backup-pod.yaml
```

- `tar czf -` writes the archive to **stdout**. `kubectl exec` streams it to the laptop, and `>` saves it. Nothing is written inside the pod.
- The scheduler puts `pvc-backup` on the **same node as the PV**, because local-path volumes have node affinity.

### Step 2: upgrade

Set `enterpriseEdition.image.tag: 3.1.0` in `portainer-values.yaml`, then:

```bash
helm upgrade portainer portainer/portainer -n portainer --values portainer-values.yaml
#            ^release  ^repo/chart         ^namespace   ^values
```

- Both arguments are required: `helm upgrade [RELEASE] [CHART]`.
- `-n portainer` matters because Helm keeps release history in Secrets **in the release's namespace**.
- You don't need to scale back up. The chart's `replicaCount: 1` is applied again on upgrade.

### Step 3: verify

```bash
kubectl -n portainer rollout status deploy/portainer
kubectl -n portainer get deploy portainer -o jsonpath='{.spec.template.spec.containers[0].image}'; echo
curl -sk https://portainer.test:30779/api/system/status; echo
kubectl -n portainer logs deploy/portainer | grep -iE 'migrat|ERR|FTL'
helm history portainer -n portainer
```

Result: image `portainer-ee:3.1.0`, DB migrated `2.45.4 → 3.0.0 → 3.1.0` with no errors, same InstanceID. Revision 1 is `superseded` and revision 2 is `deployed`.

### ⏪ Rollback: Helm alone is not enough

`helm rollback portainer 1` restores the **manifests** (the 2.45.4 image), **not the data on the PVC**, which 3.1.0 has already migrated forward. A full rollback needs both:

```bash
kubectl -n portainer scale deploy/portainer --replicas=0
# apply a copy of pvc-backup-pod.yaml with readOnly removed (both places), then:
kubectl -n portainer exec -i pvc-backup -- sh -c 'rm -rf /data/* && tar xzf - -C /data' \
  < backups/k8s-portainer_data-2.45.4.tgz
kubectl -n portainer delete pod pvc-backup
helm rollback portainer 1 -n portainer
```

> 💡 Helm manages manifests, not application state. The same applies to almost every stateful app on Kubernetes.

---

## 5️⃣ Friendly hostname

```bash
echo "127.0.0.1  portainer.test" | sudo tee -a /etc/hosts
getent hosts portainer.test
```

- Use **`.test`** (reserved by RFC 6761, never a real domain).
- **Avoid `.local`**: Ubuntu sends it to mDNS (Avahi), and lookups can hang or fail.
- The certificate warning stays. Portainer's self-signed cert isn't issued for any name.
- This only works on this machine, because `/etc/hosts` is checked before DNS.

---

## 🔍 Observations

- **`helm history` APP VERSION still says `2.45.4`** after the upgrade. That column is the chart's metadata (chart 245.4.0), not the running image. Check the Deployment image or `/api/system/status` instead.
- **Helm 4 restored `replicas: 1`** after the manual `kubectl scale --replicas=0`.
- **The 3.x migration** logged `flagging Kubernetes endpoints for namespace access policy migration`. Check **Environments → local → Namespaces** to confirm access still looks right.
- **Add-ons:** the Docker-standalone Portainer logs `Addons require a Kubernetes deployment with an in-cluster ServiceAccount`. This in-cluster instance does **not**, so add-ons are available here.
- **The DB isn't encrypted at rest** (`proceeding without encryption key`). The chart supports `dbEncryption.existingSecret`, which is a hardening follow-up.
- **`/api/status` is deprecated.** Use `/api/system/status`.

---

## ⏭️ Next

- [ ] **Ingress / Gateway API on 443** for `https://portainer.test` with no port: recreate the cluster with a 443 mapping, install Traefik, restore the PVC backup, check Portainer's `trusted_origins` (CKA Services & Networking)
- [ ] **DB encryption** via `dbEncryption.existingSecret`
- [ ] **KubeSolo as an Edge environment**: enable Edge Compute and move the port mappings off `127.0.0.1` so a VM can reach 30776/30779
