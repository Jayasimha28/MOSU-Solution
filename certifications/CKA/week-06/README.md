# Week 06 — Cluster Architecture, Installation & Configuration

**CKA Domain:** Cluster Architecture, Installation & Configuration (25%)
**Week:** 06 · **Score so far:** 28/28 (100%)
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
