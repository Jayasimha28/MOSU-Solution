# Week 05 — Troubleshooting

**CKA Domain:** Troubleshooting (30%)
**Week:** 05 · **Score so far:** 4/4 (100%)
**Status:** In Progress
**Date:** 2026-09-28

---

## Why This Week Is Prioritized

Checked the current official syllabus (Kubernetes v1.35, [linuxfoundation.org](https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka/)) against progress so far. Troubleshooting is now the single largest domain at **30%** and hadn't been directly covered — Weeks 1-4 covered Workloads & Scheduling, Services & Networking, and Storage/RBAC, but no dedicated cluster-component troubleshooting. Reordered to tackle this before continuing the original "Upcoming Topics" list (ETCD Backup & Restore, Cluster Upgrades).

---

## Tasks Completed

| Task | Topic | Score |
|------|-------|-------|
| task-01-troubleshooting-scheduler | Diagnose and fix a broken static pod (kube-scheduler) | 4/4 |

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
