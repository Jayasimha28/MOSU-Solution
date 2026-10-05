# 🏗️ 02 — MisterShell Architecture

What MisterShell is, what runs inside it, and how the four deployment topologies map onto Kubernetes.

> 📚 Sources: [Get Started](https://mistershell.com/get-started), [Deployment docs](https://mistershell.com/docs/deployment), and the startup logs from the [kind install](../01-kind-install/install.md).

---

## 🧭 What is MisterShell?

MisterShell is a **self-hosted, lightweight platform for privileged access management (PAM) and infrastructure operations**.

- 🖥️ **Browser sessions** to managed resources over SSH, RDP and web apps, with no client needed
- 📹 **Session monitoring and recording**
- 📝 **Change review** and **automation execution**
- 👥 **Team collaboration**
- 🔌 **No agents** on managed devices and **no inbound firewall rules**. Workers connect outbound over HTTPS.
- 🤖 Optional external LLM (10 providers supported)
- 🔐 Optional identity provider: LDAP, OIDC, SAML (SAML is a Pro feature)
- 🆓 Free edition: up to **25 resources** without a license

---

## 📦 Components

| Image | Role |
|---|---|
| `mistershell/core` | Control plane, API, UI and an embedded worker |
| `mistershell/worker` | Remote worker placed near managed environments. Connects outbound to Core. |
| `mistershell/proxy` | Optional: external guest access |
| `mistershell/sensor` | Optional: intrusion detection |

### What runs inside the Core container (All-in-One)

```mermaid
flowchart LR
    U[👤 User browser] -->|HTTPS 443| NG[Nginx<br/>TLS :443 / HTTP :80]
    SSHC[💻 SSH client] -->|:2222| GW[SSH gateway]
    subgraph CORE["📦 mistershell/core pod"]
        NG --> API[MisterShell API]
        GW --> API
        API --> PG[(PostgreSQL<br/>/data/db)]
        API --> NATS[(NATS JetStream<br/>/data/nats)]
        API --> EW[Embedded worker]
    end
    EW -->|SSH / RDP / Web| R[🖥️ Managed resources]
    PVC[(💾 PVC /data)] -.-> PG
    PVC -.-> NATS
```

### Ports

| Port | Purpose |
|---|---|
| `443` | HTTPS and WebSocket (UI, API, worker connections) |
| `80` | Plain HTTP. Redirects to HTTPS if `ENABLE_HTTP_REDIRECT=true`. |
| `2222` | Native SSH gateway |
| `6222` / `7222` | Routes between cores (multi-core only) |
| `4222` / `9222` | Internal NATS client and WebSocket (seen in logs, not exposed) |
| `5201` | Internal iperf3 network tests (seen in logs) |

---

## 🗺️ Deployment topologies

```mermaid
flowchart LR
    A["1️⃣ All in One<br/>1 container<br/>everything embedded"] --> B["2️⃣ HA Cluster<br/>3+ cores, 1 region<br/>external DB, Redis, S3, LB"]
    B --> C["3️⃣ Distributed<br/>1 core per region<br/>central DB + GSLB"]
    C --> D["4️⃣ Distributed HA<br/>3+ cores per region<br/>per-region LB + central DB"]
```

| Topology | Use case | Single point of failure? | You must provide |
|---|---|---|---|
| 1️⃣ All in One | Evaluation, small estates | Yes, the whole pod | A PVC |
| 2️⃣ HA Cluster | Production in one region | No, at the app tier | Postgres, Redis, object store, load balancer |
| 3️⃣ Distributed | Users or resources in several regions | Yes, per region | Central DB, GSLB |
| 4️⃣ Distributed HA | Large, multi-region, critical | No | Per-region LB, central DB, Redis, object store, GSLB |

> 🔑 From the docs: *"MisterShell makes its own application tier highly available… but it depends on you to run the load balancer / GSLB, the database, the app-state store, and the object store."*

### Shared services required for multi-core

| Service | Requirement | Why |
|---|---|---|
| Relational DB (Postgres) | Highly available | Cluster leadership uses DB leases. If the DB is down, failover fails. |
| Redis (app state) | `maxmemory-policy noeviction` | Shared application state must never be evicted |
| Object store (S3-compatible) | Durable | Session recordings |
| Load balancer / GSLB | Sticky enough for WebSockets | Spreads users and workers across cores |
| Stable `NODE_ID` per core | Must not change across restarts | Leader election |

---

## 🛰️ Workers and routing

- Workers register with Core's **public URL** using an **auth token**, over an **outbound** HTTPS/WebSocket connection only.
- Each worker is bound to a **location**. A task runs on an online worker in its target location.
- Run **2 or more workers per location** so tasks keep running if one worker goes down.

```mermaid
flowchart LR
    subgraph DC1["🏢 Site A (location: dc1)"]
        W1[worker] --> RA[🖥️ servers]
        W2[worker] --> RA
    end
    subgraph DC2["☁️ Site B (location: aws-eu)"]
        W3[worker] --> RB[🖥️ VMs]
    end
    W1 -->|outbound 443| LB[⚖️ LB / Ingress]
    W2 -->|outbound 443| LB
    W3 -->|outbound 443| LB
    LB --> CORE[MisterShell Core]
```

---

## ☸️ Recommended Kubernetes architecture (draft)

### 🧪 Lab / evaluation (current)

The [kind install](../01-kind-install/install.md): one Deployment with `Recreate`, a RWO PVC and a ClusterIP Service reached by port-forward.

### 🏭 Production target: HA Cluster on Kubernetes

```mermaid
flowchart TB
    USR[👤 Users] --> ING[🌐 Ingress / Gateway<br/>TLS via cert-manager<br/>WebSocket enabled]
    WRK[🛰️ Remote workers] --> ING
    ING --> SVC[Service mistershell]
    subgraph NS["namespace: mistershell"]
        SVC --> C0[core-0]
        SVC --> C1[core-1]
        SVC --> C2[core-2]
        C0 <-->|6222/7222| C1
        C1 <-->|6222/7222| C2
    end
    C0 & C1 & C2 --> PG[(🐘 Postgres HA<br/>CloudNativePG)]
    C0 & C1 & C2 --> RD[(🔴 Redis<br/>noeviction)]
    C0 & C1 & C2 --> S3[(🪣 Object store<br/>MinIO / S3)]
```

| Concern | Recommendation |
|---|---|
| Core workload | **StatefulSet** with 3 replicas. Stable pod names give a stable `NODE_ID`. Add a headless Service for the core-to-core routes on 6222/7222. |
| Spreading | `topologySpreadConstraints` / pod anti-affinity across nodes and zones, plus a `PodDisruptionBudget` with `minAvailable: 2` |
| Database | CloudNativePG cluster with 3 instances, or a managed Postgres (RDS / Cloud SQL) |
| Redis | Redis with `maxmemory-policy noeviction`, using Sentinel or a managed service |
| Recordings | S3-compatible bucket (MinIO in the lab, S3 in production) |
| TLS | Terminate at the Ingress using cert-manager, as the docs recommend for production |
| Secrets | `DB_ENCRYPTION_KEY` in an external secret store (External Secrets Operator / Vault). **Back it up.** |
| Web sessions | Only grant `SYS_ADMIN` and Unconfined AppArmor if web-app sessions are needed. Isolate those pods on dedicated nodes. |
| Network | NetworkPolicies: Ingress → core:443/80, core ↔ core:6222/7222, core → DB/Redis/S3 only |
| Upgrades | Rolling upgrades within a major version. **Cold upgrade across major versions.** Back up the DB and encryption key first. |
| Identity | OIDC (e.g. Keycloak / Entra ID) for SSO |

> ⚠️ This is a **draft**. The HA design still needs to be checked against the full docs, especially the exact environment variables for the external DB, Redis and object store, and how `NODE_ID` is set.

---

## ❓ Open questions

- [ ] Exact environment variables for external Postgres, Redis and object store
- [ ] Is `NODE_ID` derived automatically, or set explicitly?
- [ ] Sizing guidance (CPU and memory per core, per worker)
- [ ] Is there an official Helm chart or operator coming?
- [ ] What exactly is in the Pro edition vs Free (SAML, HA, …)?
- [ ] How are recordings retained and expired?
