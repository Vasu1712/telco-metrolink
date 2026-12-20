# Taking MetroLink Network Audit to Production (10,000-Device Scale)

Moving this prototype from 6 static config files to a live regional telecom operator with 10,000+ multi-vendor routers requires four architectural upgrades: **automated read-only ingestion, defense-in-depth security, horizontal scale across both the audit engine and AI tools, and strict human-in-the-loop governance.**

## 1. Automated, Read-Only Data Access
- **Zero ad-hoc SSH scraping from the web app:** Replace local `.txt` files with an event-driven ingestion pipeline pulling inventory and topology from **NetBox** (Source of Truth) and running configs from **Oxidized** (Git-backed config archive).
- **Change-triggered & scheduled snapshots:** Trigger incremental re-audits whenever Oxidized pushes a commit (recording commit SHA, author, and timestamp) alongside a nightly full-fleet reconciliation sweep.
- **Live operational state:** Pair static config checks with read-only **gNMI** streaming telemetry (IS-IS adjacency state, BGP prefix counts, optical DOM alarms) so the UI distinguishes *latent config drift* from *active forwarding impact*.

## 2. Security, Privacy & Least Privilege
- **Secret redaction at ingestion:** Strip or mask credentials (`key 7`, SNMPv3 auth/priv keys, BGP MD5 passwords) at the ingestion boundary **before** storing configs or exposing them to tools—ensuring secrets never leak into the audit database, LLM context, chat logs, or lower-privilege views.
- **Network isolation & RBAC:** Deploy inside the operator's management VRF behind **OIDC** SSO with role-based access: NOC viewers see scores and findings, senior engineers access raw configs and what-if simulations, and only compliance admins can approve changes to `rules.yaml`.
- **Self-hosted LLM boundary:** The prototype already runs locally via Ollama so configs never leave the host. In production, serve an open-weight model on internal GPU nodes with **vLLM** behind the same read-only tool layer, adding prompt-injection sanitization on untrusted config strings (interface descriptions, login banners) and immutable audit logs of every prompt, tool call, and cited response.

## 3. Scaling from 6 to 10,000 Devices
- **Decoupled worker pipeline:** Parsing 10,000 configs (50–200 KB each) and running 50+ device rules is embarrassingly parallel. Publish config-change events to **Apache Kafka**, where stateless Python workers normalize multi-vendor configs (Cisco IOS-XR, Juniper Junos, Nokia SR OS) into an **OpenConfig-aligned schema** stored in **PostgreSQL** (`JSONB` for parsed state + indexed relational tables for findings).
- **Incremental graph & network-scope rules:** Model links and L3 adjacencies in **PostgreSQL with pgRouting** so audit findings and topology live in one transactional store. Scope network-wide checks (MTU mismatches, duplicate Prefix-SIDs, asymmetric IGP metrics) to affected **IS-IS areas** rather than recomputing the global graph on every router change.
- **Bounded AI tools & evals:** At 10,000 devices, returning raw fleet-wide lists would overflow the model's context window. Upgrade the LangGraph tools to enforce server-side filtering, top-K pagination, and pre-aggregated summaries, and gate prompt, rule, or model upgrades behind an automated **trajectory and citation-grounding eval suite**.
- **Hierarchical UI:** Replace flat topology SVG rendering with **Region → POP → Router** drill-downs, server-side pagination on findings, and cached risk rollups per region, vendor, and owner team.

## 4. Human in the Loop
- **Read-only by construction:** The audit service and AI assistant hold **zero write credentials** to network devices—even under hallucination or prompt injection, the system physically cannot push a config change.
- **GitOps remediation & pre-flight validation:** When fix-drafting is enabled, the assistant submits a candidate diff to a **ServiceNow** change ticket and Git Merge Request, pre-validated in **Batfish** and requiring peer approval plus maintenance-window scheduling before **Cisco NSO** deploys it with `commit confirmed` rollback.
- **Audited rule waivers:** Support time-bound, ticket-linked policy exceptions (for approved legacy hardware or active migrations) versioned alongside `rules.yaml` in Git so engineers aren't desensitized by permanent false positives.