# Portainer Server Upgrade — 2.45.1 → 2.45.4 (LTS) → 3.1.0 (STS)

Hands-on runbook for upgrading the **Portainer BE server** (Docker standalone container), done in two hops with a backup before each.

> Scope: this upgrades the **Portainer server** only. Agents on connected environments are covered under **🔌 Agents & cka-lab**.

## 🧭 Context

| Item | Value |
|---|---|
| Date | 2026-11-28 |
| Host | Ubuntu (ThinkPad E14 Gen 3), apt `docker-ce` |
| Starting version | **2.45.1 LTS** (`portainer/portainer-ee:lts`, DB migrated 2.39.3 → 2.45.1 on 2026-09-29) |
| Target 1 | **2.45.4 LTS** — patch on the same track |
| Target 2 | **3.1.0 STS** — new major, one-way DB migration |
| Data volume | `portainer_data` → `/data` |
| Extra network | `kind` (so Portainer can reach the `cka-lab` cluster) |
| Backups dir | `upgrade_evidence/portainer-backups/` (git-ignored) |

### Why two hops?

```mermaid
flowchart LR
    A[2.45.1 LTS] -->|backup #1| B[2.45.4 LTS]
    B -->|backup #2| C[3.1.0 STS]
    C -. rollback = restore backup #2 .-> B
```

- Going to the latest patch on your current track first is the safer path: a 2.45.x → 2.45.x upgrade is small and easy to verify.
- Backup #2 is the **fallback point for 3.x**. After 3.1.0 migrates the DB, 2.x images can no longer read it.

### LTS vs STS (Portainer release tracks)

| Track | Docker tag | Meaning |
|---|---|---|
| LTS | `:lts` / `:latest` | Long-term support, fewer feature changes, longer support window |
| STS | `:sts` | Short-term support, newest features, shorter support window |

> 💡 Pin an explicit version tag (`:2.45.4`, `:3.1.0`) instead of `:lts`. A floating tag can silently change versions on the next `docker pull`.

---

## 🧠 Core concept — the container is disposable

All Portainer state (users, environments, settings, license, stacks metadata) lives in the **`portainer_data` volume** (`/data/portainer.db`). The container itself holds nothing.

So an upgrade means:
1. Stop and remove (or rename) the old container
2. Start a new container from the new image **on the same volume**
3. On first start, Portainer **migrates the DB** to the new version

---

## ✅ Step 0 — Record how the current container runs

You recreate the container by hand, so capture its config first.

Run every command from the `upgrade_evidence/` folder (next to `DOC/`). Paths use `$PWD`, so no host-specific paths end up in the notes. Backups land in `upgrade_evidence/portainer-backups/`, which is git-ignored because it contains keys and the DB:

```bash
cd upgrade_evidence        # run every step from this folder
```

```bash
docker inspect portainer --format '{{.Config.Image}}'
docker inspect portainer --format '{{json .Mounts}}' | python3 -m json.tool
docker inspect portainer --format '{{json .HostConfig.PortBindings}}'
docker inspect portainer --format '{{.HostConfig.RestartPolicy.Name}}'
docker inspect portainer --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}'
curl -sk https://localhost:9443/api/system/status
```

Expected:

| Setting | Value |
|---|---|
| Mounts | `portainer_data:/data`, `/var/run/docker.sock:/var/run/docker.sock` |
| Ports | `8000` (Edge tunnel), `9443` (HTTPS UI) |
| Restart | `always` |
| Networks | `bridge kind` ← **`kind` is added by hand later; easy to forget** |

Pre-pull images (keeps downtime to seconds):

```bash
docker pull portainer/portainer-ee:2.45.4
docker pull portainer/portainer-ee:3.1.0
```

---

## 💾 Step 1 — Backup #1 (2.45.1)

```bash
docker stop portainer
mkdir -p "$PWD/portainer-backups"
docker run --rm -v portainer_data:/data:ro -v "$PWD/portainer-backups":/backup alpine \
  tar czf /backup/portainer_data-2.45.1.tgz -C /data .
ls -lh "$PWD/portainer-backups"
```

- **Why stop first?** `portainer.db` is written to while Portainer runs, so copying it live can give you an inconsistent backup.
- **Why an `alpine` container?** It mounts the volume directly, so you don't need `sudo` to read `/var/lib/docker/volumes/...`.

---

## ⬆️ Step 2 — Upgrade to 2.45.4 LTS

```bash
docker rename portainer portainer-2.45.1-old      # keep for quick rollback

docker run -d --name portainer --restart=always \
  -p 8000:8000 -p 9443:9443 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v portainer_data:/data \
  portainer/portainer-ee:2.45.4

docker network connect kind portainer
```

Verify:

```bash
curl -sk https://localhost:9443/api/system/status               # "Version":"2.45.4"
docker logs portainer 2>&1 | grep -iE 'migrat|error|fatal'
```

UI checks at https://localhost:9443:
- [ ] Login works
- [ ] License still active (**Settings → Licenses**)
- [ ] Local Docker environment listed and browsable
- [ ] Users / teams intact

When everything checks out:

```bash
docker rm portainer-2.45.1-old
```

---

## 💾 Step 3 — Backup #2 (2.45.4) — the 3.x fallback

```bash
docker stop portainer
docker run --rm -v portainer_data:/data:ro -v "$PWD/portainer-backups":/backup alpine \
  tar czf /backup/portainer_data-2.45.4.tgz -C /data .
ls -lh "$PWD/portainer-backups"
```

📖 **Before continuing:** read the 3.1.0 release notes (docs.portainer.io → Release notes) and check for breaking changes or removed features.

---

## 🚀 Step 4 — Upgrade to 3.1.0 STS

```bash
docker rename portainer portainer-2.45.4-old

docker run -d --name portainer --restart=always \
  -p 8000:8000 -p 9443:9443 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v portainer_data:/data \
  portainer/portainer-ee:3.1.0

docker network connect kind portainer
docker logs -f portainer          # watch the migration; Ctrl+C when settled
```

Verify:

```bash
curl -sk https://localhost:9443/api/system/status               # "Version":"3.1.0"
docker logs portainer 2>&1 | grep -iE 'migrat|error|fatal'
```

UI checks:
- [ ] Login works
- [ ] License still active
- [ ] Local Docker environment OK
- [ ] What's new / changed in the UI → note it under **Observations** below

---

## ⏪ Rollback (only if 3.1.0 breaks)

You need **both** backup #2 **and** the 2.45.4 image/container.

```bash
docker rm -f portainer
docker run --rm -v portainer_data:/data -v "$PWD/portainer-backups":/backup alpine \
  sh -c 'rm -rf /data/* && tar xzf /backup/portainer_data-2.45.4.tgz -C /data'
docker rename portainer-2.45.4-old portainer
docker start portainer
curl -sk https://localhost:9443/api/system/status               # back to 2.45.4
```

Once 3.1.0 has been stable for a while, clean up:

```bash
docker rm portainer-2.45.4-old
docker rmi portainer/portainer-ee:lts portainer/portainer-ee:2.45.4
```

---

## 🔌 Agents & cka-lab

- An upgraded server needs **matching agent versions** on any agent-connected environments.
- As of 2026-11-28 there is **no Portainer Agent in `cka-lab`**. The cluster was rebuilt fresh on 2026-10-05, so the agent from `02-kind-cluster-onboarding` is gone.
- To re-onboard cka-lab after the upgrade, follow `02-kind-cluster-onboarding/` but use the **agent manifest the 3.1.0 UI generates** (**Environments → Add environment → Kubernetes → Agent**), so the agent version matches the server.

---

## 🛟 Alternative: built-in backup

Portainer BE also has its own backup under **Settings → General → Backup Portainer**:
- Downloads a `.tar.gz` (optionally password-protected), or sends it to S3 on a schedule
- Restore happens from the **initial setup screen** of a fresh instance

Try it once on 3.1.0 and compare it to the volume-tar approach used above.

---

## 📝 Execution log

Executed 2026-11-28. Times are local; container logs are in UTC.

| Step | Status | Time | Notes |
|---|---|---|---|
| 0 — Record config | ✅ | 02:11 | Captured in `upgrade_evidence/portainer-evidence.txt` |
| 1 — Backup #1 (2.45.1) | ✅ | 02:21 | `portainer_data-2.45.1.tgz` (127K) |
| 2 — Upgrade 2.45.4 | ✅ | 02:24 | Migrated 2.45.1 → 2.45.4, 0 ERR/FTL. Evidence: `step2-*.log`, `step2-status.txt` |
| 3 — Backup #2 (2.45.4) | ✅ | 02:31 | `portainer_data-2.45.4.tgz` (93K) |
| 4 — Upgrade 3.1.0 | ✅ | 02:35 | Migrated 2.45.4 → 3.0.0 → 3.1.0, 0 ERR/FTL. Evidence: `step4-*.log`, `step4-status.txt` |
| Cleanup old containers | ✅ | ~03:10 | `portainer-2.45.1-old` and `portainer-2.45.4-old` removed; backup tarballs kept |

InstanceID stayed the same across all three versions, so it's the same instance with the same data.

> 🔒 Evidence files have the InstanceID and the Chisel tunnel fingerprint replaced with `<redacted>`. Backup tarballs are git-ignored.

## 🔍 Observations

### Migration behaviour
- **Portainer backs up its own DB before migrating:** `Backing up database | from=/data/portainer.db to=/data/backups/portainer.db.bak`. It's a useful safety net, but it lives **in the same volume**, so it doesn't replace an external backup.
- **2.45.1 → 2.45.4** (patch): only refreshed RBAC roles and user authorizations.
- **2.45.4 → 3.1.0** (major): stepped through **3.0.0** and logged `flagging Kubernetes endpoints for namespace access policy migration`. 3.x changes how namespace access is tracked for Kubernetes environments.
- Backup #2 was smaller than #1 (93K vs 127K) because Portainer's internal metrics store (`prometheus/tsdb/`) had been compacted. `portainer.db` itself was the same size.

### Things surfaced by the logs
- **`/api/status` is deprecated** (`WRN ... use the /system/status endpoint instead`). This runbook now uses `/api/system/status`.
- **The DB is not encrypted at rest:** `encryption key file not present ... proceeding without encryption key`. Portainer reads a key from `/run/portainer/portainer` (a Docker secret named `portainer`). In 3.1.0 there's also a separate key for the add-on store (`portainer-addons`). Enabling encryption is a hardening task for later.
- **Add-ons are disabled on Docker standalone in 3.1.0:** `Addons require a Kubernetes deployment with an in-cluster ServiceAccount`. The Portainer instance running in Kubernetes (`06-portainer-server-on-k8s/`) doesn't log this warning.
- **Port 9000 (HTTP) still listens inside the container**, but it isn't published with `-p`, so only HTTPS 9443 is reachable from the host.

### Gotchas while running it
- `curl .../status` output seemed to vanish because the response has no trailing newline, so the next prompt overwrote it. Add `; echo` after the command.
- Running `curl` right after `docker run` can return nothing while Portainer is still starting. Wait a few seconds first (`sleep 10`).
- `docker network connect kind portainer` has to be run again for **every** new container. Nothing remembers it for you.
