# Week 05 — Troubleshooting

**CKA Domain:** Troubleshooting (30%)
**Week:** 05 · **Score so far:** 20/20 (100%)
**Status:** ✅ Complete
**Date:** 2026-09-28

---

## Why This Week Is Prioritized

Checked the current official syllabus (Kubernetes v1.35, [linuxfoundation.org](https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka/)) against progress so far. Troubleshooting is now the single largest domain at **30%** and hadn't been directly covered — Weeks 1-4 covered Workloads & Scheduling, Services & Networking, and Storage/RBAC, but no dedicated cluster-component troubleshooting. Reordered to tackle this before continuing the original "Upcoming Topics" list (ETCD Backup & Restore, Cluster Upgrades).

---

## Tasks Completed

| Task | Topic | Score |
|------|-------|-------|
| task-01-troubleshooting-scheduler | Diagnose and fix a broken static pod (kube-scheduler) | 4/4 |
| task-02-troubleshooting-node | Diagnose and fix a NotReady node (stopped kubelet) | 4/4 |
| task-03-troubleshooting-service | Diagnose and fix a Service with no Endpoints (selector mismatch) | 4/4 |
| task-04-troubleshooting-logs | Diagnose a crash-looping container in a multi-container Pod via logs | 4/4 |
| task-05-troubleshooting-metrics-server | Diagnose and fix missing/broken `kubectl top` (metrics-server) | 4/4 |

---

## Task 01 — Troubleshoot a Broken Control-Plane Component

### Scenario
Fault was injected live into `cka-lab` without advance notice, to simulate exam conditions: diagnose blind, using only `kubectl` and node-level tools.

### Diagnosis Steps
```bash
kubectl get nodes                              # all Ready — rules out node-level failure
kubectl get pods -n kube-system                 # kube-scheduler: CrashLoopBackOff
kubectl logs kube-scheduler-cka-lab-control-plane -n kube-system
# E... "command failed" err="stat /etc/kubernetes/scheduller.conf: no such file or directory"
```

The log immediately named the exact broken path — a typo'd `--kubeconfig` flag (`scheduller.conf` instead of `scheduler.conf`).

### Root Cause
`kube-scheduler` is a **static pod** — the kubelet on the control-plane node manages it directly from a manifest file, not via the API server. Its `/etc/kubernetes/manifests/kube-scheduler.yaml` had:
```yaml
- --kubeconfig=/etc/kubernetes/scheduller.conf   # ❌ typo — file doesn't exist
```
instead of:
```yaml
- --kubeconfig=/etc/kubernetes/scheduler.conf    # ✅ correct
```

### Fix
Static pods can't be fixed with `kubectl edit` (there's no Deployment/API object backing them) — the manifest file on the node itself has to change, and the kubelet auto-detects the file change and restarts the pod:
```bash
docker exec <control-plane-container> sed -i \
  's#--kubeconfig=/etc/kubernetes/scheduller.conf#--kubeconfig=/etc/kubernetes/scheduler.conf#' \
  /etc/kubernetes/manifests/kube-scheduler.yaml

kubectl get pods -n kube-system -l component=kube-scheduler -w
# kube-scheduler-cka-lab-control-plane   1/1   Running
```

### Verify — Scheduler Actually Works, Not Just "Running"
A `1/1 Running` static pod alone doesn't prove the *function* is restored — confirmed the scheduler actually places new pods:
```bash
kubectl create deployment sched-check --image=nginx --replicas=1
kubectl get pods -l app=sched-check -o wide
# Pod scheduled to cka-lab-worker2 — not stuck Pending
kubectl delete deployment sched-check
```

### Common Mistakes / Traps
```bash
# ❌ Trap — treating a static pod like a normal one
kubectl edit pod kube-scheduler-cka-lab-control-plane -n kube-system
# Any edit here gets silently overwritten/ignored — the kubelet is the
# source of truth for static pods, driven by the manifest file on disk,
# not the apiserver.

# ✅ Correct — edit the manifest at /etc/kubernetes/manifests/ on the
#    node the static pod runs on; kubelet watches that directory and
#    reconciles automatically (no kubectl apply needed).

# ❌ Trap — no vi/nano inside the kind control-plane container
# ✅ Correct — either `sed -i` in place via docker exec, or
#    `docker cp` the file out, edit on host, `docker cp` back in.
```

### Exam Tips
- `kubectl get pods -n kube-system` is the first move whenever something cluster-wide feels off — control-plane components (`kube-scheduler`, `kube-controller-manager`, `kube-apiserver`, `etcd`) all run as static pods there and show `CrashLoopBackOff`/`Error` just like any workload pod.
- `kubectl logs <static-pod> -n kube-system` usually names the exact failure (missing file, bad flag, wrong cert path) — check logs before assuming a deeper infra issue.
- Static pod manifests live at `/etc/kubernetes/manifests/` on whichever node runs that control-plane component (control-plane node for apiserver/scheduler/controller-manager/etcd). Recognize this pattern instantly — it's a classic CKA troubleshooting setup.
- A pod reaching `Running` isn't proof the underlying function works — for a scheduler fix specifically, prove it by scheduling a real workload, not just checking pod status.

---

## Task 02 — Troubleshoot a NotReady Node

### Scenario
Second fault, injected with zero hints this time (unlike Task 01, no advance framing about where to look).

### Diagnosis Steps
```bash
kubectl get nodes
# cka-lab-worker   NotReady

kubectl describe node cka-lab-worker
# Conditions:
#   Ready   Unknown   ...   NodeStatusUnknown   Kubelet stopped posting node status.
# Taints: node.kubernetes.io/unreachable:NoExecute, node.kubernetes.io/unreachable:NoSchedule
```

The condition message is the direct clue: `describe node` only reflects what the control plane last *heard* from that node (via the node lease) — "Kubelet stopped posting node status" means the kubelet process on the node itself has gone silent, not that something is wrong with a Kubernetes API object.

### Root Cause
The kubelet systemd service on `cka-lab-worker` had been stopped:
```bash
docker exec cka-lab-worker systemctl status kubelet
# ● kubelet.service - kubelet: The Kubernetes Node Agent
#      Active: inactive (dead)
```
With no kubelet running, the node stops renewing its lease and reporting status/heartbeats, so after the `NodeMonitorGracePeriod` the node controller marks it `NotReady` and applies `NoExecute`/`NoSchedule` taints.

### Fix
```bash
docker exec cka-lab-worker systemctl start kubelet
docker exec cka-lab-worker systemctl is-active kubelet   # active

kubectl get nodes
# cka-lab-worker   Ready
```

### Common Mistakes / Traps
```bash
# ❌ Trap — stopping at `kubectl describe node` output alone without
#            reading the Conditions/Message text, and assuming a network
#            or control-plane problem when the node itself is unreachable
#            from the API's perspective.

# ✅ Correct — the condition Reason/Message (`NodeStatusUnknown` /
#    "Kubelet stopped posting node status") tells you exactly where to
#    look next: the node's own kubelet process, not cluster objects.
#    kubectl only knows what the node last reported — it can't inspect
#    the node's OS-level state directly.
```

### Exam Tips
- A `NotReady` node with condition reason `NodeStatusUnknown` almost always means the kubelet stopped reporting — check the kubelet service on that node (`systemctl status kubelet`, `journalctl -u kubelet`) before assuming a deeper cluster-level issue.
- Existing pods on a `NotReady` node aren't immediately evicted — they get `NoExecute` tainted and evicted only after `tolerationSeconds` (default ~5 min) elapses, giving a window to fix the node before workloads are disrupted.
- In kind, each "node" is a Docker container running its own systemd + kubelet — `docker exec <node> systemctl ...` is the equivalent of SSHing into a real node in the actual exam environment.

---

## Task 03 — Troubleshoot a Service with No Endpoints

### Scenario
Third fault, also injected with zero hints. A `netdebug-lab` namespace has a `web` Deployment (2/2 Running) and a `web-svc` Service, but the Service isn't reachable.

### Diagnosis Steps
```bash
kubectl get all -n netdebug-lab
# Pods: 2/2 Running — workload itself is healthy
# Service: web-svc, ClusterIP, port 80 — object exists

kubectl describe svc web-svc -n netdebug-lab
# Selector:    app=webapp
# Endpoints:   <none>          ← the real problem: zero backing pods
```

`Endpoints: <none>` on a Service whose pods are `Running` is the signature of a **selector/label mismatch** — the Service and the Pods simply aren't pointing at each other, even though both objects are individually healthy.

### Root Cause
```bash
kubectl describe deployment web -n netdebug-lab
# Pod Template Labels: app=web

kubectl describe svc web-svc -n netdebug-lab
# Selector: app=webapp        ← doesn't match the Pods' actual label (app=web)
```

### Fix
```bash
kubectl edit svc web-svc -n netdebug-lab
# change spec.selector.app: webapp → web

kubectl describe svc web-svc -n netdebug-lab
# Endpoints: 10.244.1.3:80,10.244.2.3:80   ← populated once selector matches
```

### Verify — Actual Connectivity, Not Just Populated Endpoints
A Service's `ClusterIP` is only reachable from *inside* the cluster network — not from the host directly — so verification has to happen from a pod:
```bash
kubectl run curltest --image=busybox:1.36 --rm -it --restart=Never -n netdebug-lab -- wget -qO- web-svc
# returns nginx welcome page HTML → confirms real end-to-end connectivity
```
(`--rm -it` creates the pod, attaches, and auto-deletes it on exit — no separate cleanup step to remember.)

### Common Mistakes / Traps
```bash
# ❌ Trap — seeing Pods Running + Service existing and concluding
#            "everything looks fine" without checking Endpoints.
#            A Service is only a routing rule; if its selector doesn't
#            match any Pod labels, it silently has zero backends and
#            every request gets "Connection refused" with no error on
#            the Pod or Deployment side at all.

# ✅ Correct — `kubectl describe svc <name>` and check the Endpoints line
#    FIRST whenever a Service isn't reachable. Empty Endpoints always
#    means a selector/label mismatch (or pods not yet Ready) — check
#    that before suspecting NetworkPolicy, DNS, or kube-proxy.
```

### Exam Tips
- `kubectl get endpoints <svc>` (or the `Endpoints:` line in `describe svc`) is the single fastest signal for "is this Service wired up to any Pods at all" — check it before anything else when a Service isn't working.
- The Service's `spec.selector` must exactly match the `labels` on the target Pods (via the Deployment's pod template) — not the Deployment's own name or the Service's own name.
- Test Service reachability from inside the cluster (`kubectl run --rm -it ... -- wget/curl`), never by trying to hit a `ClusterIP` from the host — `ClusterIP` type Services are only routable inside the cluster network.

---

## Task 04 — Troubleshoot a Crash-Looping Container via Logs (Multi-Container Pod)

### Scenario
Fourth fault, zero hints. A Pod `multi-app` in `logs-lab` has two containers (`app`: nginx, `sidecar`: busybox) and shows `1/2` ready with restarts climbing.

### Diagnosis Steps
```bash
kubectl get pod multi-app -n logs-lab
# READY 1/2   STATUS Error/CrashLoopBackOff   RESTARTS climbing

kubectl describe pod multi-app -n logs-lab
# app:      State: Running, Ready: True, Restart Count: 0
# sidecar:  State: Terminated, Reason: Error, Exit Code: 1, Restart Count: N
#           Events: Back-off restarting failed container sidecar ...
```

`describe` confirms *which* container is unhealthy and that it's genuinely crashing (not just unready) — but the actual failure reason lives in that container's own output, not in `describe`.

### The Multi-Container Logs Trap
```bash
kubectl logs multi-app -n logs-lab
# Defaulted container "app" out of: app, sidecar
# ... nginx startup logs (the HEALTHY container) ...
```
Without `-c`, `kubectl logs` silently defaults to the pod's first container — here that's the healthy `app`, not the broken `sidecar`. Easy to misread this as "logs show nothing wrong" and go looking in the wrong place entirely.

### Root Cause
```bash
kubectl logs multi-app -c sidecar -n logs-lab
# FATAL: cannot connect to metrics-collector:9090
```
Targeting the actual failing container with `-c` surfaces the real error immediately. (`--previous` is the same idea, but for the *last* terminated instance of a container that has already restarted and moved on — useful when the current attempt's logs are empty or you need what an earlier crash printed.)

### Fix
A bare Pod's `spec.containers[*].command` is **immutable** after creation — confirmed by trying `kubectl edit` and `kubectl apply` first:
```bash
kubectl apply -f multi-pod.yaml
# The Pod "multi-app" is invalid: spec: Forbidden: pod updates may not change
# fields other than `spec.containers[*].image`, `spec.initContainers[*].image`,
# `spec.activeDeadlineSeconds`, `spec.tolerations` (only additions),
# `spec.terminationGracePeriodSeconds` (only relaxing a negative value)
```
Only `image` (plus a few narrow exceptions) can be changed in place — `command` isn't one of them. The fix for a bare Pod is delete + recreate:
```bash
kubectl delete pod multi-app -n logs-lab
kubectl apply -f multi-pod.yaml   # corrected sidecar command

kubectl get pod multi-app -n logs-lab
# multi-app   2/2   Running   0
```

### Common Mistakes / Traps
```bash
# ❌ Trap — reusing a stale local YAML file (captured earlier via `get -o yaml`)
#            and re-applying it after the live object changed (e.g. a
#            crash-looping container bumping resourceVersion on every
#            restart). Produces an unrelated-looking error:
kubectl apply -f multi-pod.yaml
# Error from server (Conflict): ... the object has been modified;
# please apply your changes to the latest version and try again

# ✅ Correct — re-fetch a fresh copy immediately before editing, especially
#    for any object whose status is actively changing:
kubectl get pod multi-app -n logs-lab -o yaml > multi-pod.yaml

# ❌ Trap — assuming `kubectl logs <pod>` shows the problem in a
#            multi-container pod. It only shows the FIRST container's logs,
#            silently, with just a one-line "Defaulted container" notice
#            easy to skim past.

# ✅ Correct — always pass `-c <container>` explicitly for any multi-container
#    Pod; `kubectl describe pod` names every container so you know which one.
```

### Exam Tips
- `kubectl logs <pod> -c <container>` — never assume single-container; check `kubectl describe pod` (or `kubectl get pod -o jsonpath='{.spec.containers[*].name}'`) for the full container list first.
- `kubectl logs <pod> -c <container> --previous` recovers the last crashed attempt's output when the container has already restarted since the failure you care about.
- Bare Pods are far more restrictive to patch in place than Deployment-managed Pods — for a Deployment, editing the pod template rolls out new Pods automatically; for a bare Pod, expect to delete + recreate for anything beyond `image`.
- A `Conflict`/"object has been modified" error is about a stale `resourceVersion`, not a permissions or immutability problem — the fix is just re-fetching fresh state, not changing your approach.

---

## Task 05 — Troubleshoot `kubectl top` / Missing Metrics Server

### Scenario
No fault injection this time — this was a naturally occurring gap: `kind` clusters don't ship metrics-server by default, which maps directly onto the "Monitor cluster and application resource usage" competency.

### Diagnosis Steps
```bash
kubectl top nodes
# error: Metrics API not available

kubectl get deployment -n kube-system | grep -i metrics
# (nothing) — confirms metrics-server isn't deployed at all
```

### Fix (Attempt 1) — Install metrics-server
```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml

kubectl get pods -n kube-system -l k8s-app=metrics-server
# metrics-server-...   0/1   Running   (never becomes Ready)
```

### Second Issue — kind-Specific TLS Failure
```bash
kubectl logs -n kube-system <metrics-server-pod>
# Failed to scrape node" err="Get \"https://172.18.0.2:10250/metrics/resource\":
# tls: failed to verify certificate: x509: cannot validate certificate for
# 172.18.0.2 because it doesn't contain any IP SANs" node="cka-lab-worker"
```
`kind` node kubelet certs don't carry IP SANs, so metrics-server's default strict TLS verification of each kubelet fails for every node — the pod stays `Running` but never `Ready` ("no metrics to serve").

### Fix (Attempt 2) — Allow Insecure Kubelet TLS
```bash
kubectl -n kube-system patch deployment metrics-server --type='json' \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'

kubectl rollout status deployment metrics-server -n kube-system
```

### Verify
```bash
kubectl top nodes
# NAME                    CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)
# cka-lab-control-plane   223m         1%       975Mi           4%
# cka-lab-worker          47m          0%       297Mi           1%
# cka-lab-worker2         60m          0%       259Mi           1%

kubectl top pods -A
# every pod across all namespaces reporting real CPU/memory usage
```

### Common Mistakes / Traps
```bash
# ❌ Trap — installing metrics-server and stopping at "pod is Running" —
#            it can be Running but never Ready, still leaving
#            `kubectl top` broken with no obvious pod-status symptom.

# ✅ Correct — always check the metrics-server pod's own logs, not just
#    its Ready state, when `kubectl top` still fails after installing it.

# ❌ Trap — `--kubelet-insecure-tls` disables kubelet certificate
#            verification cluster-wide for metrics-server. Fine for a
#            local kind lab; NOT something to reach for by default on a
#            real/production cluster without understanding the tradeoff.
```

### Exam Tips
- `kubectl top` requires the metrics-server *add-on* — it is not part of the core control plane and is frequently missing in bare/minimal clusters (including `kind` and some exam lab environments).
- Two independent failure layers to check in order: (1) is metrics-server even deployed (`kubectl get deployment -n kube-system`), (2) is it actually scraping successfully (its own pod logs) — a `Running` pod can still mean zero working metrics.
- `kind` clusters specifically need `--kubelet-insecure-tls` on metrics-server because of the missing IP SANs on kubelet certs — a known, documented quirk worth recognizing on sight rather than re-deriving from scratch.
