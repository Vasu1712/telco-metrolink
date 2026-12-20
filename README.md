# MetroLink Network Audit

A read-only config auditing tool, topology risk map, and grounded AI assistant for MetroLink's 6-router Cisco IOS-XR backbone. It parses router configs alongside `inventory.csv`, `topology.csv`, and `rules.yaml`, scores device risk, simulates link cuts, and answers engineering questions through a local LangGraph + Ollama agent that cites its sources.

## Quick Start

Pull the local model once (about 4.7 GB) and make sure Ollama is running:

```bash
ollama pull qwen2.5:7b
ollama serve
```

Then start the app with one command:

```bash
podman compose up --build
```

Open **http://localhost:8000**. Everything except the Assistant tab works even if Ollama isn't running; if it's down, the Assistant tab tells you how to start it.

On Linux Docker Engine, add
```bash
extra_hosts: ["host.docker.internal:host-gateway"]
```
to `compose.yaml`.

Containers on Mac can't use the GPU, so Ollama in Compose runs on the CPU. Responses would take roughly 1–3 minutes instead of 5–30 seconds. While viewing the assignment on Linux machines with an NVIDIA GPU get it fast if GPU access in Compose is enabled.

To run without containers
```bash 
pip install -r requirements.txt
uvicorn backend.app:app --port 8000
```
For frontend, run 
```bash 
cd frontend && npm i && npm run dev
```
and open port `5173`

### Tests

```bash
python3 -m unittest discover -s tests -v
```

Unit tests swap Ollama for a scripted model so the full LangGraph loop, tools, and citation checks run offline. Set `METROLINK_LIVE_LLM=1` to run the primer questions against your local Ollama instance.

## Architecture

![MetroLink high-level design: audit data flows through the audit engine into an in-memory store, which the FastAPI server and the LangGraph agent read from](data/metrolink-telco-hld.png)

The container builds the React 19 + TypeScript + Vite dashboard in a Node stage and serves `frontend/dist` and `/api/*` from the same FastAPI process on port `8000` (single origin, no CORS).

* **Audit engine (`backend/parser.py`, `graph.py`, `rule_engine.py`, `scoring.py`):** On startup, `AuditStore` parses all 6 IOS-XR configs while keeping 1-based line numbers, builds an undirected weighted graph for blast-radius and Dijkstra link-cut simulations, evaluates all 10 `rules.yaml` checks (8 device, 2 network), flags 3 beyond-rule advisories, and computes weighted risk scores.
* **Dashboard (`frontend/`):** Leaflet SVG map over bundled Natural Earth GeoJSON (`south-asia.geo.json`), so it works offline inside a management network with no tile server or API key. Clicking a router filters the side panel; clicking a link runs the what-if fiber cut; clicking a citation in chat jumps straight to the referenced finding, advisory, or router.
* **AI assistant (`backend/agent.py`, `backend/tools.py`):** A LangGraph agent backed by local Ollama (`qwen2.5:7b`, `temperature=0`, `num_ctx=16384`) with 7 read-only tools (`get_policies`, `read_config`, `get_inventory`, `get_topology`, `list_findings`, `list_advisories`, `simulate_link_failure`).
  * **Grounding guard:** If the model's first reply mentions a router, link, city, or config block without calling a tool, a `nudge` node forces one tool lookup. Tool calls are capped at 4 rounds.
  * **Citation verification:** Every tool returns structured citations alongside its text. Before returning an answer, the backend regex-checks every finding/policy/advisory ID and `file:line` reference in the response against actual tool outputs and marks any unverified reference explicitly.
  * **Read-only by construction:** No tool can write, and the app holds no device credentials. When asked to apply a fix, it returns the recommended config for human review.

## Risk Scoring

`weighted_risk = sum(severity_weight of findings on device) × criticality_multiplier`

`risk_index (0–100) = min(100, round((weighted_risk / 30.0) * 100))`

`overall_compliance = passed_checks / total_applicable_checks` (**46 / 52 = 88.5%**)

Severity weights come from `rules.yaml` (Critical `10`, High `7`, Medium `4`, Low `1`). Criticality multipliers reflect blast radius:

| Device Role / Topology | Multiplier | Routers |
| --- | --- | --- |
| Single-homed edge (SPOF) | `1.6×` | `PE2` |
| Dual-homed edge | `1.5×` | `PE1` |
| Core hub whose failure isolates an edge | `1.4×` | `P2` |
| Redundant core | `1.0×` | `P1`, `P3`, `P4` |

## Audit Summary

* **6 compliance findings:** `SEC-001` Telnet enabled on `PE2` (`PE2.txt:25`), `RTG-001` missing eBGP `maximum-prefix` on `PE1`, `NET-002` duplicate SR `prefix-sid index 13` on `P3`/`P4`, `NET-001` MTU mismatch on `L4` (`9216` vs `1514`), `RES-001` missing TI-LFA on `P2` `HundredGigE0/0/0/0`, and `OPS-001` missing NTP on `P4`.
* **3 beyond-rule advisories:** `PE2` is single-homed via `L7` (cutting `L7` or `P2` isolates `PE2` and `UPSTREAM-B`); all 6 routers depend on a single TACACS+ (`10.255.0.20`) and single Syslog (`10.255.0.50`) host; IS-IS auth uses `HMAC-MD5` with Type-7 obfuscated keys.

## Trade-Offs & Next Steps

* **Custom IOS-XR parser vs. Batfish:** Keeping a lightweight indentation-aware parser gives exact line numbers with zero heavy dependencies, at the cost of being IOS-XR specific. Next: normalize multi-vendor configs (Junos, SR OS) to OpenConfig and validate candidate fixes with Batfish.
* **In-memory store & flat SVG map:** Fast and zero-setup for 6 routers, but won't scale to thousands. Next: move to PostgreSQL + pgRouting with Kafka-driven incremental audits and Region → POP → Router map drill-downs.
* **Local 7B model vs. hosted API:** Running `qwen2.5:7b` locally keeps router configs on the machine and avoids API keys (so no mock mode is needed for normal use), at the cost of 5–30s responses on a laptop and occasional loose phrasing. Next: stream tool steps into the UI and persist multi-turn chat history.