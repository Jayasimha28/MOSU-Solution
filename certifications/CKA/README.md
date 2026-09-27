
# Certified Kubernetes Administrator (CKA) Journey

## Objective

Prepare for and pass the Certified Kubernetes Administrator (CKA) certification through structured hands-on practice, troubleshooting exercises, and mock exam preparation.

---

## Lab Environment

* Ubuntu Linux
* VS Code
* Kind Kubernetes Cluster
* kubectl
* Docker
* GitHub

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

### Upcoming Topics

* ETCD Backup & Restore
* Cluster Upgrades (kubeadm)
* CNI/CSI/CRI, Helm/Kustomize, CRDs & operators (Cluster Architecture gaps)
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
