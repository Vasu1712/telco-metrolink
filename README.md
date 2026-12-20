# MetroLink Network Config Audit & Grounded AI Assistant

A full-stack, read-only telecom configuration auditing tool, interactive topology risk visualizer, what-if link failure simulator, and grounded AI assistant built for MetroLink's 6-router Cisco IOS-XR backbone. The assistant is a small LangGraph agent on a local model served by Ollama: it reads the policies, configs, inventory and topology through read-only tools and cites where every fact came from.

## Quick Start (One Command)

The assistant needs [Ollama](https://ollama.com/download) running on the host with its model pulled (about 4.7 GB, once):
```bash
ollama pull qwen2.5:7b
ollama serve          # or start the Ollama app
```
Everything else works without it; the Assistant tab then says what's missing.

### Option 1: podman-compose (Recommended)
```bash
podman-compose up --build
```
Open **http://localhost:8000** in your browser. The image builds the React dashboard in a Node stage, so the host doesn't need Node.js. The container reaches Ollama on the host at `host.docker.internal`, which Podman and Docker Desktop both provide (on Docker Engine for Linux, add `extra_hosts: ["host.docker.internal:host-gateway"]` to `compose.yaml`).

On macOS or Windows, start the Podman VM first: `podman machine init` (first time only), then `podman machine start`. `podman-compose` runs whichever compose provider is installed (`podman-compose` or `docker-compose`). Without one, build and run the image directly:
```bash
podman build -t metrolink-audit .
podman run --rm -p 8000:8000 metrolink-audit
```

### Option 2: Local Python 3.11+ and Node.js 20.19+ (or 22.12+)
```bash
pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
uvicorn backend.app:app --reload --port 8000
```
Open **http://localhost:8000**. If the dashboard hasn't been built, that page says how to build it; the API works either way.

### Frontend Development
With the API running on port 8000:
```bash
cd frontend
npm run dev
```
Open **http://localhost:5173** for hot reload. The dev server proxies `/api` to `http://127.0.0.1:8000`; set `METROLINK_API` to proxy elsewhere. `npm run typecheck` runs TypeScript on its own.

### Running Tests
```bash
python3 -m unittest discover -s tests -v
```
The tests don't need Ollama: a scripted stand-in model drives the real agent graph and tools. `test_frontend_served` runs only after `npm run build` has produced `frontend/dist`. To also ask the real model the primer questions (about a minute), set `METROLINK_LIVE_LLM=1`.

## AI Assistant: a LangGraph Agent on a Local Model

- **Model:** [Ollama](https://ollama.com) with `qwen2.5:7b` by default, called through `langchain-ollama`. Nothing leaves the machine and there is no API key. Settings: `OLLAMA_MODEL` (any Ollama model that supports tool calling), `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`) and `OLLAMA_NUM_CTX` (context window, default 16384 tokens; Ollama's own default is small enough to silently cut off the instructions once tool results pile up).
- **Graph (`backend/agent.py`):** the standard tool loop, `agent → tools → agent → … → answer`, plus one check: if the model's first reply talks about the network (names a router, link or site, or shows config) without having used any tool, a `nudge` node sends it back once to look it up. After four rounds of tool calls the model must answer with what it has.
- **Tools (`backend/tools.py`):** read-only, one per source and one per audit result. Each prints a bracketed reference before every fact, such as `[F-003]`, `[RTG-001]`, `[PE1.txt:125-130]`, `[inventory.csv (P3)]` or `[topology.csv (L7)]`.

  | Tool | Reads |
  |---|---|
  | `get_policies` | `rules.yaml`: what each policy checks, why, severity, and who fails it now |
  | `read_config` | a router's config, whole or the blocks matching a search, with line numbers |
  | `get_inventory` | `inventory.csv`: role, model, OS version, site, loopback |
  | `get_topology` | `topology.csv`: links, and what a router's failure would cut off |
  | `list_findings` | the rule engine's findings with config evidence and fixes, compliance and risk scores |
  | `list_advisories` | the risks found beyond the 10 policies |
  | `simulate_link_failure` | the what-if shortest-path rerun for one link |

- **Grounding:** the Sources under each answer are what the tools returned, and the Tools line shows each call with its arguments. Every finding, policy, advisory and `file:line` reference in the answer is checked against the tool results: one that no tool returned is listed under the answer and marks it not grounded, as does an answer that used no tool at all.
- **Read-only by construction:** no tool can write and the app holds no router credentials, so the model can only recommend. Fixes are shown for an engineer to review.
- **No mock mode:** the brief asks for one when an LLM API needs a key. This model runs locally and needs none, but it does need Ollama; without it the rest of the dashboard works and the Assistant tab explains how to start it. The tests replace the model with a scripted one.
- **Limits of a 7B model:** it picks the right tool and cites real sources reliably, but it sometimes paraphrases loosely or adds a fix line of its own. The reference check catches invented references, not invented config. A larger model answers better: set `OLLAMA_MODEL`, for example to `qwen2.5:14b`.

## Architecture

- **`backend/parser.py`**: Indentation-aware Cisco IOS-XR block parser that preserves **1-based line numbers** for every statement, joined with `inventory.csv`, `topology.csv`, and `rules.yaml`.
- **`backend/graph.py`**: Pure-Python weighted undirected graph (zero heavy graph dependencies) supporting neighbor/blast-radius analysis and **Bonus: What-If Link Failure Simulation** (all-pairs Dijkstra shortest-path recalculation over IGP metrics).
- **`backend/rule_engine.py`**: Evaluates all 10 rules from `rules.yaml` (8 device-scoped + 2 network-scoped: `NET-001` MTU match and `NET-002` Prefix-SID uniqueness) with exact line-level evidence, plus an **Advisory Detector** for real-world risks outside the 10 rules.
- **`backend/scoring.py`**: Combines `rules.yaml` severity weights (`critical: 10`, `high: 7`, `medium: 4`, `low: 1`) with transparent device criticality multipliers.
- **`backend/agent.py`** and **`backend/tools.py`**: The assistant, a LangGraph agent on a local Ollama model, and the read-only tools it gets every fact from (see above).
- **`backend/app.py`**: FastAPI REST API that also serves the built dashboard (`frontend/dist`) from the same origin, so no CORS is needed.
- **`frontend/`**: React 19 + TypeScript dashboard built with Vite. The topology is drawn on a map of South India at the real site locations, routers colored by weighted risk (each color also has a shape and a label) and links colored by finding severity. Click a router to focus it and filter the panel; click a link to simulate a fiber cut. The side panel holds findings with config evidence, advisories, router and link tables, and the grounded assistant, whose sources link back to the findings and routers they cite. The basemap is bundled [Natural Earth](https://www.naturalearthdata.com/) boundary data (public domain), so the map needs no tile server, API key or internet access.

## Risk Scoring Formula

| Factor | Value | Rationale |
|---|---|---|
| Severity Weights (`rules.yaml`) | Critical `10`, High `7`, Medium `4`, Low `1` | Directly loaded from `rules.yaml`. |
| `PE` (Single-Homed SPOF — `PE2`) | **1.6×** | Customer/internet edge *and* single-link dependency (`L7`). |
| `PE` (Dual-Homed Edge — `PE1`) | **1.5×** | Customer-facing & external eBGP transit exposure. |
| `P` (Sole Uplink Hub — `P2`) | **1.4×** | Core transit router whose failure isolates `PE2`. |
| `P` (Redundant Core — `P1`, `P3`, `P4`) | **1.0×** | Standard redundant core transit nodes. |

- **Per-Device Weighted Risk:** `sum(severity_weight of findings affecting device) * criticality_multiplier`
- **Normalized Risk Index (0–100):** `min(100, round((weighted_risk / 30.0) * 100))`
- **Overall Compliance %:** `passed_checks / total_applicable_checks * 100` (46 / 52 = **88.5%** across all 6 devices and 7 links).

## Audit Findings Summary (6 Compliance Findings + 3 Advisories)

1. **`SEC-001` (Critical) — `PE2`**: Telnet server enabled (`PE2.txt:25`).
2. **`RTG-001` (Critical) — `PE1`**: eBGP peer `100.64.0.1` (`UPSTREAM-A`, AS 64500) missing `maximum-prefix`.
3. **`NET-002` (Critical, Network) — `P3`, `P4`**: Duplicate Segment Routing `prefix-sid index 13` (MPLS label 16013).
4. **`NET-001` (High, Network) — `L4` (`P1`–`P3`)**: MTU mismatch (`P1` `9216` vs `P3` `1514`).
5. **`RES-001` (High) — `P2`**: Missing `fast-reroute per-prefix ti-lfa` on `HundredGigE0/0/0/0` (link `L3` to `P1`).
6. **`OPS-001` (Low) — `P4`**: No NTP server configured.

**Beyond-the-10-Rules Real-World Risks Detected:**
- **`ADV-SPOF-PE2` (High):** `PE2` (Hyderabad) is single-homed via `L7` to `P2`. Failing `L7` or `P2` completely isolates `PE2` and `UPSTREAM-B`.
- **`ADV-MGMT-REDUNDANCY` (Medium):** All 6 routers rely on a single TACACS+ server (`10.255.0.20`) and single Syslog server (`10.255.0.50`).
- **`ADV-CRYPTO-MD5` (Low):** IS-IS key chain `ISIS-KEY` uses legacy `HMAC-MD5` and reversible Cisco Type-7 password obfuscation.

## Trade-Offs, Shortcuts & What I'd Do Next

- **React + Vite frontend served by FastAPI:** One container and one origin; the container build compiles the frontend in a Node stage, so running it still takes one command. The map is Leaflet over a bundled boundary basemap rather than map tiles, so it works offline and inside a management network, at the cost of street-level detail. Next step: cluster sites and drill down Site → POP → Router once the topology passes ~100 nodes.
- **Custom IOS-XR indentation parser vs. Batfish/TextFSM:** Gives exact 1-based line numbers for every evidence block with zero JVM/container bloat. Next step: plug in Batfish or vendor-neutral OpenConfig YANG models for multi-vendor (Juniper/Nokia/Arista) support.
- **In-memory store vs. Postgres/Neo4j:** Ideal for 6 routers; see `docs/PRODUCTION_NOTE.md` for scaling to 10,000+ devices.
- **Small local model vs. a hosted LLM:** Keeps router configs on the machine and costs nothing per question, at the price of 5–30 second answers on a laptop and looser wording than a frontier model. The tools, citations and reference check stay the same with any model. Next step: stream the tool steps to the chat as they happen, and keep conversation history so follow-up questions work.
