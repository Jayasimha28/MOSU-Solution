
# Certified Kubernetes Administrator (CKA) Journey

## Objective

Prepare for and pass the Certified Kubernetes Administrator (CKA) certification through structured hands-on practice, troubleshooting exercises, and mock exam preparation.

---

## Lab Environment

* Ubuntu Linux
* VS Code
* Kind Kubernetes Cluster (`cka-lab`: 1 control-plane + 2 workers, **Kubernetes v1.37.0**, kind v0.33.0)
* kubectl v1.37.3
* Docker
* GitHub

> 🎯 **Exam alignment:** the CKA exam is based on **Kubernetes v1.37** (checked 2026-12-06 on [training.linuxfoundation.org](https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka/)). The exam usually adopts a new minor version 4–8 weeks after it is released, so check that page before booking and bump the image in [kind-config.yaml](cluster-setup/kind-config.yaml) to match. Weeks 1–6 were practiced on v1.35.

---

## Progress

### Week 1

* ✅ Kubernetes Architecture
* ✅ kubectl Fundamentals
* ✅ Deployments
* ✅ Resource Requests & Limits

### Week 2

* ✅ DaemonSets
* ✅ Jobs
* ✅ CronJobs
* ✅ Taints & Tolerations
* ✅ Node Affinity
* ✅ Rollouts & Rollbacks

### Week 3

* ✅ Service Types (NodePort)
* ✅ NetworkPolicy (default-deny + scoped allow)
* ✅ CoreDNS Troubleshooting

### Week 4

* ✅ Storage (PVC + dynamic provisioning)
* ✅ RBAC (ServiceAccount + Role + RoleBinding)

### Week 5 — Troubleshooting

Reprioritized after checking the current official syllabus weighting — Troubleshooting is the largest domain (30%) and hadn't been covered yet. All 5 syllabus sub-areas now covered.

* ✅ Broken static pod (kube-scheduler) — diagnosis + fix
* ✅ NotReady node (stopped kubelet) — diagnosis + fix
* ✅ Service with no Endpoints (selector mismatch) — diagnosis + fix
* ✅ Crash-looping container in a multi-container Pod — diagnosis + fix via logs
* ✅ Missing/broken metrics-server (`kubectl top`) — diagnosis + fix

### Week 6 (In Progress) — Cluster Architecture, Installation & Configuration

`kubeadm` cluster bootstrap (init/join, HA control planes) deferred to KodeKloud/Udemy's bundled hands-on labs — `kind` wraps kubeadm internally and can't be used to practice the raw workflow. Everything else in this domain practiced on `cka-lab` as usual.

* ✅ Kustomize — base + dev/prod overlays, configMapGenerator, secretGenerator, JSON6902 + strategic-merge patches
* ✅ Blue/green deployment via `includeSelectors: true` + a switchable router Service
* ✅ RBAC live verification (real token-based tests, reinforces Week 4)
* ✅ Helm — install/upgrade/rollback/get/template/uninstall, upgrade value-loss trap, exam-style task 5/5 (first session on K8s v1.37; speed still needs a drill)

### Upcoming Topics

* Helm speed drill (target ≤ 8 min per task)
* CRDs & operators
* ETCD Backup & Restore
* Cluster Upgrades (kubeadm) — via KodeKloud/Udemy labs
* Mock Exams

---

## Repository Structure

```text
week-01/
week-02/
week-03/
week-04/
week-05/
week-06/
```

Each task contains:

* Hands-on lab
* YAML manifests
* Notes
* Validation steps
* Lessons learned

---

## Goal

Build practical Kubernetes administration skills while documenting the learning journey in a public GitHub portfolio.
