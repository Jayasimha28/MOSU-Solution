# Portainer DB Inspection with `bbolt`

How to look inside Portainer's database safely: take a backup, extract a **copy**, and read it with the `bbolt` CLI. Includes a comparison of the 2.45.x data from the upgrade lab.

> 🔒 Rule: **never open the live DB, and never commit a DB copy.** Always work on a copy taken from a backup, in a folder outside the repo.

## 🧠 What database does Portainer use?

Portainer has **no SQL database and no DB server**. It uses **BoltDB (bbolt)**: an embedded key-value store in a single file, opened by the Portainer process itself. etcd uses the same engine.

| File in `/data` | Contents |
|---|---|
| `portainer.db` | Main DB: users, teams, roles, environments, stacks, settings, license, GitOps… as **buckets** (≈ tables) of **JSON values** |
| `portainer.edb` | Same thing, when encryption at rest is enabled (secret key file) |
| `useractivity.db` | Separate BoltDB: `AuthActivityLog`, `UserActivityLog` |
| `addonstore.db` | 3.x add-on data, always encrypted. Only exists where add-ons are enabled (not on Docker standalone) |
| `backups/portainer.db.bak` | Automatic copy Portainer takes **before every migration** |
| `prometheus/` | Embedded Prometheus TSDB (metrics), not BoltDB |

Why not open the live file:
- BoltDB holds an **exclusive file lock**, so a second reader hangs while Portainer runs.
- A tool that writes could **corrupt** it.
- The Portainer image is distroless (no `ls`, no shell), so you can't poke around inside the container anyway. Use a helper container or pod.

There's **no official GUI**. The supported interfaces are the Portainer UI and API. `bbolt` is the official BoltDB CLI and works fine for read-only learning on a copy.

---

## ⚙️ One-time setup

```bash
go install go.etcd.io/bbolt/cmd/bbolt@v1.3.11     # pinned: works with Go 1.22
echo 'export PATH="$PATH:$HOME/go/bin"' >> ~/.bashrc
source ~/.bashrc                                  # or open a new terminal
which bbolt
```

> If you see `Command 'bbolt' not found`, the terminal was opened before `PATH` was updated. Run `source ~/.bashrc`. Don't install `bolt-lmm`, which Ubuntu suggests: it's an unrelated statistics package.

---

## 🔁 Workflow: backup → extract → inspect

### 1. Take a backup

**Docker** (from `upgrade_evidence/`), see `05-portainer-server-upgrade/`:
```bash
docker stop portainer
docker run --rm -v portainer_data:/data:ro -v "$PWD/portainer-backups":/backup alpine \
  tar czf /backup/portainer_data-<version>.tgz -C /data .
docker start portainer
```

**Kubernetes** (from `portainer-k8s-lab/`), see `06-portainer-server-on-k8s/`:
```bash
kubectl config current-context                       # kind-portainer-lab
kubectl -n portainer scale deploy/portainer --replicas=0
kubectl -n portainer get pods                        # wait until gone
kubectl apply -f pvc-backup-pod.yaml
kubectl -n portainer wait --for=condition=Ready pod/pvc-backup --timeout=60s
kubectl -n portainer exec pvc-backup -- tar czf - -C /data . > backups/k8s-portainer_data-<version>.tgz
kubectl delete -f pvc-backup-pod.yaml
kubectl -n portainer scale deploy/portainer --replicas=1
```
Scale back up by hand here. Only a `helm upgrade` would restore the replica count for you.

### 2. Extract only the DB files, outside the repo

One folder per copy makes comparisons easy:
```bash
mkdir -p ~/portainer-db-explore/<label> && cd ~/portainer-db-explore
tar xzf <repo>/portainer/<backup-dir>/<backup>.tgz -C <label> ./portainer.db ./useractivity.db
```

### 3. Inspect (read-only)

```bash
bbolt check   <label>/portainer.db                              # integrity, expect OK
bbolt buckets <label>/portainer.db                              # list buckets
bbolt get     <label>/portainer.db version VERSION              # SchemaVersion, Edition
bbolt keys    --format hex <label>/portainer.db <bucket>        # record IDs
bbolt get     --parse-format hex <label>/portainer.db <bucket> <hexkey> | python3 -m json.tool
```

### 4. Clean up

```bash
rm -rf ~/portainer-db-explore      # copies contain password hashes, license, settings
```

---

## 🪤 Gotchas

| Symptom | Cause | Fix |
|---|---|---|
| `get` returns nothing / JSON parse error | Most buckets use **8-byte big-endian binary IDs** as keys (`0000000000000003` = ID 3); the shell mangles the raw bytes | `keys --format hex` + `get --parse-format hex` |
| Text buckets work without flags | `version` uses the text key `VERSION` | No flags needed |
| A missing bucket shows "1 key" when counted | `bbolt` prints `bucket not found` to **stdout**, and `wc -l` counts it | Check the output, or use `2>&1` and look for the message |
| Viewer hangs | Pointed at the **live** file (exclusive lock) | Use a copy from a backup |

---

## 📊 Findings: 2.45.x data (2026-11-28)

Three copies compared, all `bbolt check` = OK, `Edition: 3` (BE):

| Label | Source | SchemaVersion |
|---|---|---|
| `docker-v2451` | Docker backup #1 | 2.45.1 |
| `docker-v2454` | Docker backup #2 | 2.45.4 |
| `k8s-v2454` | K8s PVC backup | 2.45.4 |

### Buckets
- 2.45.4 has **56 buckets**.
- **2.45.1 → 2.45.4: one new bucket, `scoped_kubeconfigs`** (empty). It was created by the patch upgrade.
- **Docker vs K8s (same version): identical bucket lists.** The schema depends on the version, not on the platform.

### Records per bucket (non-empty only)

| Bucket | docker 2.45.1 | docker 2.45.4 | k8s 2.45.4 |
|---|---|---|---|
| alert_managers | 1 | 1 | 1 |
| alert_rules | 14 | 14 | 14 |
| api_key | 1 | 1 | 0 |
| cloudcredentials | 4 | 4 | 0 |
| endpoint_groups | 1 | 1 | 1 |
| endpoints | 1 | 1 | 1 |
| license | 1 | 1 | 1 |
| roles | 6 | 6 | 6 |
| settings / ssl / snapshots / version | 1 each | 1 each | 1 each |
| sources | 1 | 1 | 0 |
| stacks | 2 | 2 | 0 |
| users | 1 | 1 | 1 |
| workflows | 2 | 2 | 0 |

- The **patch upgrade kept every record.** Counts are identical for 2.45.1 → 2.45.4.
- The **fresh K8s instance** has only the defaults: 1 admin, 6 roles, 14 built-in alert rules, 1 environment. There are no stacks or GitOps sources/workflows yet.
- `stacks` (2) ↔ `sources` (1) ↔ `workflows` (2): in the 2.45 GitOps model, stacks are tracked as workflow artifacts that point at a source.

### Environments (`endpoints` bucket)

| Instance | Id | Name | Type | URL |
|---|---|---|---|---|
| Docker | 3 | local | **1** (Docker) | `unix:///var/run/docker.sock` |
| K8s | 1 | local | **5** (Kubernetes, local) | `https://kubernetes.default.svc` |

- Docker's environment ID **3** is the `endpoint_id=3` seen in the migration logs (`executing post init migration for environment`).
- The K8s Portainer reaches its own cluster through the in-cluster API Service `kubernetes.default.svc`, using its ServiceAccount.

### Roles
- 6 built-in roles: Environment Administrator, Helpdesk User, Standard User, Read-only User, Operator, Namespace Operator.
- Authorization count per role is **identical in all three copies** (1:206, 2:72, 3:160, 4:67, 5:91, 6:26). Role 1's authorization list is identical 2.45.1 → 2.45.4.
- So the migration step `refreshing RBAC roles` **rewrote the roles without changing them** in this patch.

### Users
- `users` records hold `Id`, `Role` (1 = admin), `Password` (**bcrypt hash: never print or share it**), `EndpointAuthorizations`, `PortainerAuthorizations`, `ThemeSettings`, …

---

## ⏭️ Next: compare with 3.1.0

1. Take a K8s backup at 3.1.0 (workflow step 1), saved as `backups/k8s-portainer_data-3.1.0.tgz`.
2. Extract it to `~/portainer-db-explore/k8s-v310`.
3. Compare:
   ```bash
   bbolt get k8s-v310/portainer.db version VERSION                      # SchemaVersion 3.1.0?
   diff <(bbolt buckets k8s-v2454/portainer.db) <(bbolt buckets k8s-v310/portainer.db)
   ```
   Lines starting with `>` are buckets new in 3.1.0. Look for **namespace access** (moved out of the `portainer-config` ConfigMap in 3.x) and the **GitOps reconciliation** buckets.
