# Week 06 — Cluster Architecture, Installation & Configuration

**CKA Domain:** Cluster Architecture, Installation & Configuration (25%)
**Week:** 06 · **Score so far:** 41/42 (98%)
**Status:** In Progress
**Date:** 2026-09-28

---

## Scope Note

This domain also covers `kubeadm` cluster bootstrap (init/join) and HA control planes. That specific piece is deferred to KodeKloud/Udemy's bundled hands-on labs rather than local VirtualBox/Vagrant VMs — `kind` (used for the rest of this repo's labs) wraps `kubeadm init`/`join` internally and can't be used to practice the raw bootstrap workflow. Everything else in this domain (Helm, Kustomize, CRDs/operators) is practiced here on `cka-lab` as usual.

---

## Tasks Completed

| Task | Topic | Score |
|------|-------|-------|
| task-01-kustomize | Base + environment overlays (dev/prod), configMapGenerator, secretGenerator, JSON6902 patches | 16/16 |
| task-02-bluegreen | Blue/green deployment via `includeSelectors: true`, switchable router Service, strategic-merge patch | 8/8 |
| task-03-rbac-live-verification | Live token-based RBAC verification (not just `can-i`) reinforcing Week 4 | 4/4 |
| task-04-helm | Helm lifecycle: repo, install, upgrade, rollback, `get`, `template`, uninstall (on K8s v1.37) + speed drill | 5/5 (~45 min) · drill 1: 5/5 (~22 min) · drill 2: 3/4 (~17 min) · drill 3: 4/4 coached |

---

## Task 01 — Kustomize: Base + Environment Overlays

### Objective
Deploy the same nginx workload differently across two environments from a single shared base, using Kustomize — no duplicated YAML between environments.

- `base/` — a plain Deployment + Service, nothing environment-specific
- `overlays/dev/` — 1 replica, `nginx:1.25`, namespace `dev-lab`
- `overlays/prod/` — 3 replicas, `nginx:1.27`, namespace `prod-lab`, plus an `env: prod` label

### Final Structure
```text
task-01-kustomize/
├── base/
│   ├── deployment.yaml
│   ├── service.yaml
│   └── kustomization.yaml
└── overlays/
    ├── dev/
    │   └── kustomization.yaml
    └── prod/
        └── kustomization.yaml
```

`base/kustomization.yaml`:
```yaml
resources:
- deployment.yaml
- service.yaml
```

`overlays/dev/kustomization.yaml`:
```yaml
resources:
- ../../base
namespace: dev-lab
images:
- name: nginx
  newTag: "1.25"
replicas:
- name: nginx-deployment
  count: 1
```

`overlays/prod/kustomization.yaml`:
```yaml
resources:
- ../../base
namespace: prod-lab
images:
- name: nginx
  newTag: "1.27"
replicas:
- name: nginx-deployment
  count: 3
labels:
- pairs:
    env: prod
```

### Verify — Render Before Applying
```bash
kubectl kustomize overlays/dev    # confirm namespace/replicas/image before touching the cluster
kubectl kustomize overlays/prod
```

### Apply and Confirm Real Divergence
```bash
kubectl apply -k overlays/dev
kubectl apply -k overlays/prod

kubectl get deploy,svc -n dev-lab -o wide
# nginx-deployment   1/1   ...   nginx:1.25

kubectl get deploy,svc -n prod-lab -o wide
# nginx-deployment   3/3   ...   nginx:1.27

kubectl get pods -n dev-lab -o wide     # 1 pod, Running
kubectl get pods -n prod-lab -o wide    # 3 pods, Running
```
Confirmed both environments actually diverged as intended — not just that `kubectl apply` succeeded, but that the live replica counts and running images differ per environment, from one shared `base/`.

### Extension 1 — `configMapGenerator`

Added `envFrom: - configMapRef: name: app-config` to `base/deployment.yaml`, referencing a ConfigMap that doesn't exist in `base/` itself — each overlay generates its own version:

```yaml
# overlays/dev/kustomization.yaml (added)
configMapGenerator:
- name: app-config
  literals:
  - APP_ENV=development
  - APP_MESSAGE=Hello from DEV
```
```yaml
# overlays/prod/kustomization.yaml (added)
configMapGenerator:
- name: app-config
  literals:
  - APP_ENV=production
  - APP_MESSAGE=Hello from Prod
```

**Key behavior:** `kubectl kustomize overlays/dev` renders the ConfigMap as `app-config-m8m767f5g8` — Kustomize appends a **content hash suffix** to the name, and automatically rewrites the Deployment's `configMapRef.name` to match. This is the entire point of using a generator over a hand-written ConfigMap: editing the literals changes the hash, which creates a genuinely *new* ConfigMap object with a new name — and since that's a Pod template change (the reference name changed), it forces a real rolling restart. A plain ConfigMap edited in place does **not** restart Pods referencing it, silently leaving stale config running.

Verified live:
```bash
kubectl apply -k overlays/dev
kubectl apply -k overlays/prod

kubectl exec -n dev-lab deploy/nginx-deployment -- env | grep APP_
# APP_ENV=development
# APP_MESSAGE=Hello from DEV

kubectl exec -n prod-lab deploy/nginx-deployment -- env | grep APP_
# APP_ENV=production
# APP_MESSAGE=Hello from Prod
```

### Extension 2 — `secretGenerator`

Same pattern as `configMapGenerator`, but for Secrets — added a second `envFrom` entry (`secretRef: name: db-secret`) to `base/deployment.yaml`, and a `secretGenerator` block to both overlays:

```yaml
# overlays/dev/kustomization.yaml (added)
secretGenerator:
- name: db-secret
  literals:
  - DB_PASSWORD=devpass123
```

**Key difference from ConfigMap:** rendered Secret stores the value **Base64-encoded** (`DB_PASSWORD: ZGV2cGFzczEyMw==`), not plaintext — but this is encoding, not encryption. Verified:
```bash
echo "ZGV2cGFzczEyMw==" | base64 -d
# devpass123
```
Anyone with `get`/`list` RBAC permission on `secrets` can trivially reverse it. Base64 exists purely so the Secret object can safely transport arbitrary binary-safe data through the API — it is not a security boundary by itself. RBAC (who can `get secrets`, who can `exec` into a Pod that has the value injected) is the actual boundary. See Task 03 for a live demonstration of this.

The kubelet **decodes it automatically** before injecting into the container — confirmed the container's own `env` output shows the real plaintext (`DB_PASSWORD=devpass123`), never the Base64 form. Encoding is purely a Secret-object storage detail, invisible to the running process.

Same hash-suffix + auto-rewire behavior as ConfigMap generators (`db-secret-4896bchhcd`), same reasoning: editing the literal creates a new Secret object, forcing a real rolling restart — a plain in-place Secret edit does not.

### Extension 3 — JSON6902 Patch (prod-only resource limits)

`overlays/prod/patch.yaml`:
```yaml
- op: add
  path: /spec/template/spec/containers/0/resources
  value:
    limits:
      cpu: "500m"
      memory: 512Mi
    requests:
      cpu: "250m"
      memory: 256Mi
```

Referenced from `overlays/prod/kustomization.yaml`:
```yaml
patches:
- path: patch.yaml
  target:
    kind: Deployment
    name: nginx-deployment
```

Confirmed `overlays/dev` (and `base`) render with **no** `resources` block at all — the patch is prod-only, applied to nothing else.

**Verify this actually caused a rolling restart, not an in-place update:**
```bash
kubectl apply -k overlays/prod
kubectl get rs -n prod-lab
# 3 ReplicaSets total; only the newest has DESIRED/CURRENT/READY = 3, the
# older two are scaled to 0 — proves a new ReplicaSet was created, not an
# in-place edit of existing Pods
kubectl get pods -n prod-lab -o wide
# current Pods are freshly created (age resets, RESTARTS: 0)
```
Any change to `spec.template.spec.containers[].resources` in a Deployment is a Pod template change — the Deployment controller always reacts by creating a new ReplicaSet and rolling Pods over, even for something as small as a resource limit tweak. (Kubernetes' newer in-place Pod vertical scaling feature only applies when resizing a Pod directly via its `resize` subresource — going through a Deployment's pod template always takes the standard rolling-update path.)

### Common Mistakes / Traps
```bash
# ❌ Trap — flat scalar values for image/replica overrides:
image: nginx:1.25
replicas: 1

# ✅ Correct — both fields are structured LISTS keyed by name, since a
#    kustomization can reference resources with multiple images/Deployments:
images:
- name: nginx        # matches the container image name in the base
  newTag: "1.25"
replicas:
- name: nginx-deployment   # matches the Deployment's metadata.name
  count: 1

# ❌ Trap — the newer `labels:` field also needs a nested structure,
#    not a flat map (that flat-map form is the OLDER, now-deprecated
#    `commonLabels:` field instead):
labels:
  env: prod
# error: invalid Kustomization: json: cannot unmarshal object into
# Go struct field Kustomization.labels of type []types.Label

# ✅ Correct:
labels:
- pairs:
    env: prod
# (add `includeSelectors: true` under the same list entry if the label
#  should also propagate into spec.selector.matchLabels / pod template
#  labels — by default it only touches each object's top-level metadata.labels)

# ❌ Trap — `cp` with multiple source args and multiple directory-looking
#            paths treats only the LAST argument as the destination and
#            copies everything else INTO it:
cp -r kustomization.yaml ./base/ ./overlays/dev/ ./overlays/prod/
# → copies the file AND recursively copies base/ and overlays/dev/ as
#   whole subdirectories into overlays/prod/

# ✅ Correct — copy files into one destination at a time, or use a loop:
for d in base overlays/dev overlays/prod; do cp kustomization.yaml "$d/"; done

# ❌ Trap — putting a mapping key right after another key on the same line
#            in a JSON6902 patch's `value:` field:
- op: add
  path: /spec/template/spec/containers/0/resources
  value: limits:
            memory: 512Mi
# Invalid YAML — a scalar/key and a new mapping key can't share a line.

# ✅ Correct — `value:` on its own line, nested keys properly indented
#    (each level 2 spaces deeper than its parent):
- op: add
  path: /spec/template/spec/containers/0/resources
  value:
    limits:
      cpu: "500m"
      memory: 512Mi
    requests:
      cpu: "250m"
      memory: 256Mi
```

### Exam Tips
- There's no `kubectl create kustomization` — kustomization.yaml is one of the object kinds you write by copying a working example from kubernetes.io docs and editing it, rather than generating imperatively. (General rule: prefer `kubectl create/run --dry-run=client -o yaml` wherever an imperative generator exists — Deployments, Services, ConfigMaps, etc. — and fall back to docs copy-paste only for kinds that have none, like Kustomize files, NetworkPolicy, DaemonSet, StatefulSet.)
- Always `kubectl kustomize <dir>` to render and eyeball the output *before* `kubectl apply -k` — catches wrong field names/structure without touching the cluster.
- `images:` and `replicas:` overrides match by **name** (container image name / resource name respectively) — get that name wrong and the override silently does nothing rather than erroring.
- Clean up `status: {}` and other server-populated fields from any `--dry-run=client -o yaml` output before saving it as a manifest — those fields are never something you set.
- `configMapGenerator`/`secretGenerator` name-hashing + auto-rewiring is *why* you'd choose a generator over a hand-written ConfigMap/Secret: it's the mechanism that forces a rolling restart on config changes, which a plain in-place edit doesn't.
- Any Pod template field change on a Deployment (image, env, resources, etc.) — however small — triggers a full rolling restart via a new ReplicaSet. There's no such thing as an in-place update through the Deployment object itself.

---

## Task 02 — Blue/Green Deployment via `includeSelectors: true`

### Objective
Deploy two independent versions (`blue`, `green`) of the same base workload simultaneously, with a single "router" Service that switches traffic between them instantly — zero pod restart, zero downtime — by flipping one label in its selector.

### Why `includeSelectors` Is Required Here (Not Optional)
Without it, both overlays' Deployments would end up with the *same* selector (`app: web`) — two Deployments claiming ownership of Pods via an identical selector is a real anti-pattern; their ReplicaSet controllers would fight over the same Pods. Adding `version: blue`/`version: green` **into the selector itself** (not just object metadata) is what keeps each Deployment's Pods genuinely, structurally separate.

### Structure
```text
task-02-bluegreen/
├── base/
│   ├── deployment.yaml       # hashicorp/http-echo, args: ["-text=base version"]
│   └── kustomization.yaml
├── overlays/
│   ├── blue/
│   │   ├── kustomization.yaml
│   │   └── patch.yaml
│   └── green/
│       ├── kustomization.yaml
│       └── patch.yaml
└── router-service.yaml       # plain YAML — selector is the actual cutover switch
```

`overlays/blue/kustomization.yaml`:
```yaml
resources:
- ../../base
namespace: bluegreen-lab
namePrefix: blue-
labels:
- pairs:
    version: blue
  includeSelectors: true
patches:
- path: patch.yaml
  target:
    kind: Deployment
    name: web
```
(`overlays/green/` is identical except `green-`/`version: green`.)

`overlays/blue/patch.yaml` — JSON6902 patch overriding the echoed text:
```yaml
- op: replace
  path: /spec/template/spec/containers/0/args/0
  value: "-text=Blue Version"
```

`router-service.yaml` — the actual cutover mechanism:
```yaml
apiVersion: v1
kind: Service
metadata:
  name: web-router
  namespace: bluegreen-lab
spec:
  selector:
    app: web
    version: blue    # ← flipping this is the entire blue/green switch
  ports:
  - port: 80
    targetPort: 5678
```

### Verify — Both Versions Run Independently
```bash
kubectl apply -k overlays/blue
kubectl apply -k overlays/green
kubectl apply -f router-service.yaml

kubectl get pods -n bluegreen-lab --show-labels
# blue-web-...   app=web,version=blue
# green-web-...  app=web,version=green
```
Confirmed the patch correctly targeted each Deployment by its **pre-`namePrefix` name** (`web`) even though the rendered object is `blue-web`/`green-web` — Kustomize resolves patch targets before the namePrefix transform is applied.

### Verify — The Actual Cutover
```bash
kubectl run bluegreen-test --image=busybox:1.36 --rm -it --restart=Never -n bluegreen-lab -- wget -qO- web-router
# Blue Version

kubectl patch svc web-router -n bluegreen-lab -p '{"spec":{"selector":{"version":"green"}}}'

kubectl run bluegreen-test --image=busybox:1.36 --rm -it --restart=Never -n bluegreen-lab -- wget -qO- web-router
# Green Version
```
Also confirmed via `kubectl get pods -n bluegreen-lab` that neither Deployment's Pods restarted across the switch (same names/ages) — the cutover is purely a Service-selector change, nothing at the workload level moves.

### Immutable-Selector Lesson, Hit Firsthand
Before landing on this design, first tried adding `includeSelectors: true` to an **already-existing** Deployment (from the earlier `env: prod` labeling exercise) and re-applying:
```bash
kubectl apply -k overlays/prod
# service/nginx configured               ← Service selector IS mutable, updated fine
# The Deployment "nginx-deployment" is invalid: spec.selector: Invalid value:
# {"matchLabels":{"app":"nginx","env":"prod"}}: field is immutable
```
Confirms precisely why this defaults to `false`: a Deployment's `spec.selector` is immutable once created, but a Service's `spec.selector` is not. Fixed by deleting and recreating just the Deployment (`kubectl delete deployment ... && kubectl apply -k ...`) — the Service didn't need to be touched at all.

### Extension — Strategic-Merge Patch (annotation on `blue-web`)

Added a second, independent patch to `overlays/blue/kustomization.yaml` — this time a **strategic-merge patch** instead of JSON6902's `op`/`path`/`value` list:

```yaml
patches:
- path: patch.yaml              # JSON6902 (existing)
  target:
    kind: Deployment
    name: web
- path: annotation-patch.yaml   # strategic-merge (new)
  target:
    kind: Deployment
    name: web
```

`overlays/blue/annotation-patch.yaml` — just a partial Deployment YAML, no `op`/`path` needed:
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  annotations:
    deployed-by: jay
```

Rendered output confirmed both patches applied together cleanly — the annotation appeared alongside the existing `-text=Blue Version` args override, with labels/selectors untouched.

**Verify this did NOT trigger a rolling restart** (unlike every previous patch/generator change):
```bash
kubectl apply -k overlays/blue
kubectl get pods -n bluegreen-lab -l version=blue -o wide
# same Pod names, same AGE as before — zero restart
```
Reason: `metadata.annotations` on the Deployment is **outside** `spec.template` — it describes the Deployment object itself, not the Pods it manages. Only changes inside `spec.template.spec.*` (the Pod template) trigger a new ReplicaSet. This completes the full picture from Task 01's rollout lessons:

| Change type | Where it lives | Triggers rolling restart? |
|---|---|---|
| Resource limits, image, env, command | `spec.template.spec.*` | ✅ Yes — new ReplicaSet |
| Annotation on the Deployment itself | `metadata.annotations` | ❌ No — same Pods |

### Common Mistakes / Traps
```bash
# ❌ Trap — testing a Service cutover via `kubectl port-forward svc/<name>`.
#            port-forward to a Service resolves ONE backing Pod when the
#            connection is first established and stays bound to that same
#            Pod for the life of the process — it does NOT continuously
#            re-resolve endpoints the way real in-cluster traffic (via
#            kube-proxy) does. Changing the Service's selector afterward has
#            no effect on an already-running port-forward.

# ✅ Correct — stop (Ctrl+C) and restart `kubectl port-forward` after any
#    Service selector/endpoint change, to force it to re-resolve. For
#    genuine per-request load-balancing behavior, test via a Pod inside the
#    cluster (`kubectl run --rm -it ... -- wget ...`) instead, not port-forward.
```

### Exam Tips
- Two Deployments with an identical selector is a real, unsafe anti-pattern — always give co-existing variants of a base a distinguishing selector label (`includeSelectors: true` is how Kustomize does this cleanly from a shared base).
- Kustomize's `patches:` `target.name` matches the **pre-transform** resource name (before `namePrefix`/`nameSuffix` are applied) — write patch targets against the name as it appears in your own YAML, not the final rendered name.
- A blue/green cutover done right is just a **Service selector change** — nothing at the Pod/Deployment level needs to move, which is exactly why it's instant and zero-downtime.
- `kubectl port-forward` to a Service is a debugging convenience bound to one Pod at connection time — never treat it as equivalent to real Service load-balancing/routing behavior when verifying a fix.
- A strategic-merge patch is just a **partial object** — only the fields you name get merged in, nothing else needs restating. A JSON6902 patch is an explicit `op`/`path`/`value` list. Either can target the same object; pick whichever is less typing for the specific change (a single new field → strategic-merge; adding into a list at a specific index, or an operation that isn't a simple field set → JSON6902).
- Multiple `patches:` entries in one `kustomization.yaml` apply independently and compose — order matters only if they touch the exact same field.
- Only changes inside `spec.template.spec.*` trigger a Deployment rollout. A patch/edit to the Deployment's own `metadata` (annotations, labels not flowing into the selector) never restarts Pods.

---

## Task 03 — RBAC Live Verification (reinforces Week 4)

### Objective
Prove RBAC's per-verb, per-resource scoping with **real API calls against a real unprivileged identity** — not just `kubectl auth can-i` predictions — building on the ServiceAccount + Role + RoleBinding pattern from Week 4.

### The `--token` vs Client-Certificate Gotcha
First attempt used `kubectl --token=$TOKEN get secrets -n prod-lab` directly, alongside the existing admin kubeconfig — and it worked, unexpectedly, even with **zero** RoleBindings for the new ServiceAccount. Diagnosed via:
```bash
kubectl --token="$TOKEN" auth whoami
# Username: kubernetes-admin
# Groups:   [kubeadm:cluster-admins system:authenticated]
```
The `--token` flag did **not** override authentication — the request still authenticated via the kubeconfig's existing TLS client certificate (`kubernetes-admin`), which the API server's x509 authenticator accepted before the bearer token was ever considered. `--token` alone doesn't strip out a client cert already present in the active context.

**Fix:** built a separate kubeconfig context with *only* a token, no client cert:
```bash
kubectl config set-credentials demo-user --token="$TOKEN"
kubectl config set-context demo-user-ctx --cluster=kind-cka-lab --user=demo-user --namespace=prod-lab
kubectl --context=demo-user-ctx auth whoami
# Username: system:serviceaccount:prod-lab:demo-user   ← now genuinely testing as this identity
```

### Verified Live, Step by Step
```bash
kubectl create serviceaccount demo-user -n prod-lab

# Step 1 — no bindings at all
kubectl --context=demo-user-ctx get secrets -n prod-lab
# Error: Forbidden: cannot list resource "secrets" ...
kubectl --context=demo-user-ctx exec -n prod-lab <pod> -- env
# Error: Forbidden: cannot get resource "pods" ...

# Step 2 — grant only secret read access
kubectl create role secret-reader --verb=get,list --resource=secrets -n prod-lab
kubectl create rolebinding secret-reader-binding --role=secret-reader --serviceaccount=prod-lab:demo-user -n prod-lab
kubectl --context=demo-user-ctx get secrets -n prod-lab
# NAME                   TYPE     DATA   AGE   ← now works
kubectl --context=demo-user-ctx exec -n prod-lab <pod> -- env
# still Forbidden — unaffected by the secrets grant

# Step 3 — separately grant exec access
kubectl create role pod-exec-role --verb=get,create --resource=pods,pods/exec -n prod-lab
kubectl create rolebinding pod-exec-binding --role=pod-exec-role --serviceaccount=prod-lab:demo-user -n prod-lab
kubectl --context=demo-user-ctx exec -n prod-lab <pod> -- env
# now works too
```

| Step | `get secrets` | `exec` |
|---|---|---|
| No bindings | ❌ Forbidden | ❌ Forbidden |
| + `secret-reader` Role | ✅ Allowed | ❌ Forbidden |
| + `pod-exec-role` Role | ✅ Allowed | ✅ Allowed |

Confirms RBAC grants are additive and fully independent per verb/resource — granting one permission never implicitly grants another, and nothing else about the cluster changed between steps.

### Common Mistakes / Traps
```bash
# ❌ Trap — assuming `kubectl --token=<token>` fully overrides identity
#            when the active kubeconfig context still has a client
#            certificate configured. The x509 authenticator can win over
#            the bearer token, silently testing as the WRONG identity.

# ✅ Correct — verify identity first with `kubectl auth whoami` (or
#    `--as=` impersonation instead of a real token, if cluster-admin
#    privileges allow it) before trusting any Forbidden/Allowed result.
#    For a completely clean test, build a separate kubeconfig context
#    (`kubectl config set-credentials` + `set-context`) with only a
#    token — no client cert — so there's no ambiguity.
```

### Exam Tips
- `kubectl auth whoami` (newer kubectl versions) is the fastest way to confirm which identity a given kubeconfig context/token actually resolves to — use it before debugging "why does this Role/RoleBinding seem to not be working."
- `kubectl auth can-i --as=` is a fast policy prediction; a real token-based test via a separate context is the only way to prove an identity *actually* behaves as expected end-to-end (including things like whether the referenced ServiceAccount itself even exists — see Week 4's `pod-reader-sa` naming-mismatch lesson).
- Role permissions are additive across every RoleBinding referencing the same subject — there's no "deny" rule in Kubernetes RBAC, only grants. Removing access means removing/editing the RoleBinding or Role, not adding a negative rule.
- A ConfigMap/Secret's value being readable via `exec` has nothing to do with Base64 vs plaintext storage — it's entirely about who has `pods/exec` RBAC permission on that specific Pod.

---

## Task 04 — Helm: Chart Lifecycle

### Objective
Manage an application end to end with Helm: find a chart and its versions, install with overrides, upgrade without losing settings, roll back, inspect what is actually deployed, and clean up. Practiced on `cka-lab` **Kubernetes v1.37.0** (the current exam version), Helm v4.0.0, chart `podinfo/podinfo` (6.15.0 → 6.17.0). Helm v3 and v4 share every command used here.

### Core Concepts
| Term | Meaning |
|---|---|
| Chart | Package of templated manifests + default `values.yaml` |
| Release | One installed instance of a chart (name + namespace) |
| Revision | Numbered snapshot of a release; every install/upgrade/rollback adds one |
| Values precedence | chart defaults < `-f file.yaml` < `--set` |

Release state lives in **Secrets in the release namespace**: `sh.helm.release.v1.<release>.v<revision>` (type `helm.sh/release.v1`). That is what `history` and `rollback` read.

### Walkthrough — Verified Live
```bash
# Find a chart and its versions (CHART VERSION ≠ APP VERSION in general — --version means CHART version)
helm repo add podinfo https://stefanprodan.github.io/podinfo && helm repo update
helm search repo podinfo --versions
helm show values podinfo/podinfo --version 6.16.0 > /tmp/defaults.yaml   # editable copy of defaults

# Install a pinned version with overrides
helm install web podinfo/podinfo --version 6.16.0 -n helm-lab --create-namespace \
  --set replicaCount=2 --set ui.message="v1 from helm"
helm list                 # EMPTY — only looks at the current namespace (default)
helm list -n helm-lab     # web  helm-lab  1  deployed  podinfo-6.16.0
helm get values web -n helm-lab          # only user-supplied overrides
helm get values web -n helm-lab --all    # computed: defaults + overrides
k get secrets -n helm-lab                # sh.helm.release.v1.web.v1
```

### The Upgrade Trap — Values Are NOT Carried Over
```bash
helm upgrade web podinfo/podinfo --version 6.17.0 -n helm-lab --set ui.message="v2 from helm"
k get deploy -n helm-lab
# web-podinfo   1/1   ← replicaCount=2 from rev 1 silently LOST, chart default (1) applied
helm get values web -n helm-lab
# ui:
#   message: v2 from helm      ← replicaCount is gone
```

| Upgrade style | Values used |
|---|---|
| no `--set` / `-f` at all | previous release's values reused |
| `--set x=…` / `-f file` | chart defaults + **only** what this command passes ⚠️ |
| `--reuse-values --set x=…` | previous values + `x`, merged against the **old** chart's defaults |
| `--reset-then-reuse-values --set x=…` | **new** chart defaults + previous values + `x` ✅ best across chart version bumps |
| `-f values.yaml` with everything | exactly what you pass — explicit and safe |

### Rollback Creates a NEW Revision
```bash
helm rollback web 1 -n helm-lab
helm history web -n helm-lab
# 1  superseded  podinfo-6.16.0  Install complete
# 2  superseded  podinfo-6.17.0  Upgrade complete
# 3  deployed    podinfo-6.16.0  Rollback to 1      ← history only moves forward
```
The Pods came back with the **same ReplicaSet hash** as revision 1 (`94c868578`): identical Pod template → the Deployment reuses the old ReplicaSet instead of creating a new one.

### Render, Inspect, Clean Up
```bash
# helm template = offline render, no cluster contact, no release created
helm template web podinfo/podinfo --version 6.17.0 --set replicaCount=3 --kube-version 1.37.0 > rendered.yaml
# → also renders the chart's `helm test` hook Pods (templates/tests/) — they are NOT part of a normal install

# --dry-run shows REVISION: 5 / pending-upgrade, but `helm history` is unchanged — nothing stored
helm upgrade web podinfo/podinfo --version 6.17.0 -n helm-lab -f web-values.yaml --dry-run=client

# What is ACTUALLY deployed (stored manifest of the current revision, no test hooks)
helm get manifest web -n helm-lab

helm uninstall web -n helm-lab
k get all,secrets -n helm-lab   # No resources — workloads AND all revision Secrets gone (no rollback possible)
k get ns helm-lab               # namespace survives — Helm never deletes namespaces
# use `helm uninstall --keep-history` to keep the revision Secrets
```

### Exam-Style Task (5/5, ~45 min vs 8 min target)
> 1. Install `podinfo/podinfo` **6.15.0** as release `api` in new ns `team-a`: 3 replicas, NodePort Service on 30080.
> 2. Upgrade to **6.16.0** keeping all settings; set UI color `#ff0000`.
> 3. Roll back to the revision that ran 6.15.0.
> 4. Save the manifest of the **currently deployed** release to `/tmp/cka/api-manifest.yaml`.
> 5. Save all releases in all namespaces to `/tmp/cka/releases.txt`.

```bash
helm install api podinfo/podinfo --version 6.15.0 -n team-a --create-namespace \
  --set replicaCount=3,service.type=NodePort,service.nodePort=30080      # or -f task-04-helm/values-api.yaml
helm upgrade api podinfo/podinfo --version 6.16.0 -n team-a \
  --reset-then-reuse-values --set ui.color="#ff0000" --dry-run=client  # dry-run first, then for real
helm rollback api 1 -n team-a          # → rev 3 "Rollback to 1" (also reverts the color — it was a rev-2 value)
mkdir -p /tmp/cka
helm get manifest api -n team-a > /tmp/cka/api-manifest.yaml
helm list -A > /tmp/cka/releases.txt
```
Verified: rev 3 deployed on `podinfo-6.15.0`, 3/3 Ready, NodePort 30080, saved manifest byte-identical to `helm get manifest`.

### Hit Live: `--reuse-values` + Chart Version Bump → nil pointer
```bash
helm upgrade api podinfo/podinfo -n team-a --reuse-values --version 6.16.0 --set ui.color="#ff0000" --dry-run=client
# Error: UPGRADE FAILED: podinfo/templates/tests/spiffe.yaml:1:14
#   executing ... at <.Values.spiffe.enabled>: nil pointer evaluating interface {}.enabled
```
Diagnosis: diff the defaults of both chart versions — `spiffe:` exists in 6.16.0's `values.yaml` but not in 6.15.0's. `--reuse-values` builds from the previous release's values (computed from **6.15.0** defaults), so the new template reads a key that doesn't exist. Fix: `--reset-then-reuse-values`, or no reuse flag plus `-f <saved values>`. Both dry-run to the same manifest.

### Common Mistakes / Traps
```bash
# ❌ Trap — one --set followed by bare key=value args
helm install api podinfo/podinfo --set replicaCount=3 service.type=NodePort
# Error: expected at most two arguments, unexpected arguments: service.type=NodePort
# ✅ Correct — repeat --set, or comma-separate: --set replicaCount=3,service.type=NodePort

# ❌ Trap — forgetting the RELEASE positional arg
helm upgrade podinfo/podinfo --version 6.17.0 -n helm-lab
# Error: "helm upgrade" requires 2 arguments
# ✅ Correct — helm upgrade RELEASE CHART ...

# ❌ Trap — using `helm template` for "the currently deployed manifest"
helm template api podinfo/podinfo -n team-a --kube-version=1.37.0 > api-manifest.yaml
# → renders LATEST chart (WARN selected=6.17.0) with DEFAULT values: replicas 1, ClusterIP — not what's running
# ✅ Correct — helm get manifest api -n team-a   (reads the stored revision; no chart/version needed)

# ❌ Trap — `helm template` offline fails on charts with a kubeVersion constraint
# Error: chart requires kubeVersion: >=1.23.0-0 which is incompatible with Kubernetes v1.20.0
# (Helm v4 offline default is v1.20.0; install/upgrade ask the API server so they're unaffected)
# ✅ Correct — add --kube-version <cluster version from `k version`>

# ❌ Trap — `helm get values X > file` writes a "USER-SUPPLIED VALUES:" header line into the file
# ✅ Correct — helm get values X -n NS -o yaml > file   (clean, valid values file)

# ❌ Trap — `-A` on helm get/status/history (unknown shorthand flag: 'A')
# ✅ Only `helm list` takes -A; get/status/history/rollback take RELEASE + -n NS
```

### Exam Tips
- Always pass `-n <ns>` to every Helm command — releases are namespaced and `helm list` without it silently shows nothing.
- Before any upgrade: `helm get values REL -n NS` to see what you'd lose; prefer `--reset-then-reuse-values` when the chart version changes.
- `helm history` before `helm rollback` — pick the revision by the CHART column, not by assuming "previous = N-1".
- "Currently deployed" questions → `helm get manifest|values`. "Generate manifests" questions → `helm template` (+ `--kube-version` if it complains).
- `--dry-run=client` on install/upgrade/rollback costs seconds and caught a broken upgrade here before it was applied.

### Speed Drill 1 (5/5 correct, ~22 min vs 10 min limit — down from ~45)
> 1. Install `podinfo/podinfo` **6.14.1** as `frontend` in new ns `web-prod`: 2 replicas, `ui.message="CKA drill"`, `logLevel=debug`.
> 2. Upgrade to the **latest** chart version, keep all settings, replicas → 4.
> 3. Save the current release's user-supplied values to `/tmp/drill/frontend-values.yaml` (valid values file).
> 4. Roll back to revision 1.
> 5. Uninstall but **keep history**; save the history to `/tmp/drill/history.txt`.

```bash
helm search repo podinfo/podinfo -l | head -3        # -l = --versions → latest is 6.17.0
helm install frontend podinfo/podinfo --version 6.14.1 -n web-prod --create-namespace \
  --set replicaCount=2,ui.message="CKA drill",logLevel=debug
helm upgrade frontend podinfo/podinfo --version 6.17.0 -n web-prod --reset-then-reuse-values --set replicaCount=4
mkdir -p /tmp/drill
helm get values frontend -n web-prod -o yaml > /tmp/drill/frontend-values.yaml   # AFTER the upgrade = "current"
helm rollback frontend 1 -n web-prod
helm uninstall frontend -n web-prod --keep-history
helm history frontend -n web-prod > /tmp/drill/history.txt
# 1  superseded   podinfo-6.14.1  Install complete
# 2  superseded   podinfo-6.17.0  Upgrade complete
# 3  uninstalled  podinfo-6.14.1  Uninstallation complete   ← was "Rollback to 1" — --keep-history OVERWRITES the last revision's status/description
```

Lessons from the drill:
- **Read every requirement before typing.** Missing `logLevel` on the first install cost a dry-run, install, uninstall and reinstall — the single biggest time loss. Fixing it via upgrade instead would have been *wrong*: step 4's rollback to revision 1 would restore the values without `logLevel`.
- **Helm silently ignores unknown keys:** `--set replicasCount=4` (typo) → no error, chart default stays. Only a dry-run or `helm get values` catches it.
- **Check a values key in the rendered output by its rendered form**, not its name: `logLevel: debug` appears as `--level=debug` in the container command.
- `helm install --dry-run=client` never contacts the cluster → hits the offline `kubeVersion` v1.20.0 default (Helm v4). Use `--dry-run=server`. (`upgrade` dry-runs read the release from the cluster, so they're unaffected.)
- `helm uninstall --dry-run` is a plain boolean — `=client`/`=server` are rejected.
- `kubens` isn't on the exam machine; the built-in equivalent (Helm respects it too) is `k config set-context --current --namespace=<ns>`.
- kubectl muscle memory: it's `helm rollback`, not `helm rollout`; and `helm history|get|status|upgrade` always need the RELEASE name first.
- `ls` the output directory at the end — a typo created a stray `/tmp/drill/history.txt.`, and graders check exact filenames.

### Speed Drill 2 — CKA-style CRD handling (3/4 first pass → 4/4 after fix, ~17 min)
> 1. Template `traefik/traefik` **43.0.1** for release `traefik` in ns `traefik-system`, **including CRDs**, to `/tmp/helm2/traefik-full.yaml` (install nothing).
> 2. Install the same chart/version as `traefik` in new ns `traefik-system`: CRDs **not** installed, Deployment **2 replicas**.
> 3. One release somewhere is in a **failed** state — find it, uninstall it (no history), write `<namespace>/<release>` to `/tmp/helm2/failed-release.txt`.
> 4. Save all releases in all namespaces to `/tmp/helm2/releases.txt`.

```bash
# 3 first — quick win (good exam tactic)
helm list -A                                    # failed releases show here (or: helm list -A --failed)
echo "ops/legacy-api" > /tmp/helm2/failed-release.txt
helm uninstall legacy-api -n ops

# 1 — template omits crds/ by default
helm template traefik traefik/traefik --version 43.0.1 -n traefik-system \
  --kube-version 1.37.0 --include-crds > /tmp/helm2/traefik-full.yaml   # 25 CRDs + Deployment

# 2 — install includes crds/ by default; nested key found via indentation
helm install traefik traefik/traefik --version 43.0.1 -n traefik-system --create-namespace \
  --skip-crds --set deployment.replicas=2
k get crd | grep -c traefik                     # 0
helm get values traefik -n traefik-system       # deployment.replicas: 2  ← verify EVERY requirement landed

helm list -A > /tmp/helm2/releases.txt          # last, after all changes
```

CRDs in a chart's `crds/` folder are handled by **Helm flags, not values** (other charts, e.g. argo-cd, gate CRDs behind a values key like `crds.install` — check `helm show values` first, then `--help`):

| Command | `crds/` default | Flag |
|---|---|---|
| `helm template` | excluded | `--include-crds` |
| `helm install` | installed if not present | `--skip-crds` |
| `helm upgrade` | never touched | — |

Lessons from the drill:
- **Same slip as drill 1:** the first install missed a requirement (`replicas=2`) → partial = zero on the exam. Count requirements vs. flags before Enter; `helm get values` right after.
- **Schema charts reject bad keys** (`values.schema.json`): `--set replicas=2` → `additional properties 'replicas' not allowed`. Charts without a schema (podinfo) silently ignore them. Don't rely on either — read the dry-run.
- **Nested keys:** `replicas:` was indented under `deployment:` → `deployment.replicas`. Find the parent with `helm show values C | grep -n -B8 "  replicas:" | grep -E "^[0-9]+-[a-zA-Z]"`.
- **`helm upgrade` without `--version` silently jumped 43.0.1 → 43.1.0.** Always pin. A rollback wouldn't fix it (rev 1 had 1 replica) — re-upgrade with `--version 43.0.1` plus the values.
- Re-generate output files (`releases.txt`) after any later change — graders compare against live state.

### Drill 3 — Local Charts & `upgrade --install` (4/4 end state, coached — ~45 min)
> 1. Release `billing` exists somewhere — write **only** its chart version number to `/tmp/helm3/billing-version.txt`.
> 2. Download and **extract** `podinfo/podinfo` **6.16.0** so `/tmp/helm3/charts/podinfo/Chart.yaml` exists.
> 3. Upgrade `billing` **using the local chart**, keeping **all** existing settings, UI message → `billing v2`.
> 4. Create `/tmp/helm3/reports-values.yaml` (2 replicas, color `#00ff00`) and deploy release `reports` in **billing's namespace** from `podinfo/podinfo` 6.16.0 with **one command that works whether or not the release exists**.

New concepts here, so this was a guided run — re-test unaided in the next drill.

```bash
# 1
helm list -A                                        # billing  finance  podinfo-6.15.0
echo "6.15.0" > /tmp/helm3/billing-version.txt      # number only, not "podinfo-6.15.0"

# 2 — --untar is a boolean switch; --untardir takes a DIRECTORY (Helm creates podinfo/ inside it)
helm pull podinfo/podinfo --version 6.16.0 --untar --untardir /tmp/helm3/charts

# 3 — local chart = the directory (or .tgz), never Chart.yaml; --version doesn't apply to it
helm get values billing -n finance                  # check what "all existing settings" are FIRST
helm upgrade billing /tmp/helm3/charts/podinfo -n finance \
  --reset-then-reuse-values --set ui.message="billing v2" --dry-run=client   # then for real
# → podinfo-6.16.0, replicas 3, NodePort 30333 kept, message billing v2

# 4
cat > /tmp/helm3/reports-values.yaml <<'EOF'
replicaCount: 2
ui:
  color: "#00ff00"
EOF
helm upgrade --install reports podinfo/podinfo --version 6.16.0 -n finance \
  -f /tmp/helm3/reports-values.yaml --dry-run=server                         # then for real
# Release "reports" does not exist. Installing it now.
```

Lessons from the drill:
- `helm pull X --untar /path/Chart.yaml` → the path is a stray positional arg; the chart got extracted into the **current directory** (inside the git repo). Use `--untar --untardir <dir>`.
- `helm upgrade billing .../podinfo/Chart.yaml` → `seems to be a YAML file, but expected a gzipped archive`. Pass the chart **directory**.
- `helm upgrade --install` is the idempotent "install or upgrade" command (CI-style). Its dry-run must be `--dry-run=server` when the release doesn't exist yet (else the offline kubeVersion v1.20 error).
- **`helm show` = charts, `helm get` = releases.** `helm show values billing` fails — `billing` is a release.
- YAML values files: `key: value` (not `key=value` — that's `--set` syntax); each dot in a `--set` path = one nesting level (2 spaces); spaces only, no tabs; **quote values starting with `#`** — unquoted `#00ff00` is a comment → `color: null`. Fastest exam route: `helm show values C > vals.yaml` and edit, so indentation is already right. Check a file with `cat -A` (tabs show as `^I`).
- Heredocs: `<<'EOF'` writes text verbatim; `<<EOF` expands `$VAR`, `$(cmd)`, backticks and `\` escapes. Default to the quoted form for YAML/manifests.
- Write scratch files under `/tmp`, not the repo directory (stray `podinfo/`, `test`, `vals.yaml` all landed in `certifications/CKA/` this session).

### Quick Reference
```
helm repo add/update · helm search repo X --versions · helm show values C --version V
helm install REL CHART --version V -n NS --create-namespace --set a=1,b=2 | -f vals.yaml
helm upgrade REL CHART --version V -n NS --reset-then-reuse-values --set …
helm history REL -n NS · helm rollback REL N -n NS
helm get values|manifest REL -n NS [-o yaml] · helm list -A
helm template REL CHART --version V --kube-version X.Y.Z · helm uninstall REL -n NS [--keep-history]
```
