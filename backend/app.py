from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.agent import AssistantUnavailable, NetworkAgent
from backend.models import AssistantRequest, AssistantResponse
from backend.store import AuditStore

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("METROLINK_DATA_DIR", str(BASE_DIR / "data")))
# The React app's production build (`cd frontend && npm run build`). The container image
# builds it in its first stage. The UI and the API share one origin, so no CORS is needed;
# in development the Vite server proxies /api to this app.
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

store = AuditStore(DATA_DIR)
assistant = NetworkAgent(store)

app = FastAPI(
    title="MetroLink Network Config Audit & AI Assistant",
    version="1.0.0",
    description="Read-only telecom configuration compliance engine, topology risk visualizer, what-if simulator, and a grounded AI assistant (a LangGraph agent on a local Ollama model).",
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "devices": len(store.devices),
        "links": len(store.links),
        "assistant": assistant.status(),
    }


@app.get("/api/summary")
def get_summary() -> dict[str, Any]:
    return store.summary.model_dump()


@app.get("/api/scores")
def get_scores() -> list[dict[str, Any]]:
    return [s.model_dump() for s in store.device_scores]


@app.get("/api/findings")
def get_findings(
    device: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    scope: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    return [
        f.model_dump()
        for f in store.get_findings(
            device=device, severity=severity, rule_id=rule_id, scope=scope
        )
    ]


@app.get("/api/advisories")
def get_advisories() -> list[dict[str, Any]]:
    return [a.model_dump() for a in store.advisories]


@app.get("/api/topology")
def get_topology() -> dict[str, Any]:
    return store.get_topology_payload()


@app.get("/api/devices/{device}")
def get_device_detail(device: str) -> dict[str, Any]:
    dev_u = device.upper()
    if dev_u not in store.devices:
        raise HTTPException(status_code=404, detail=f"Device '{device}' not found")
    dev = store.devices[dev_u]
    score = store.get_device_score(dev_u)
    return {
        "device": dev.device,
        "role": dev.role,
        "model": dev.model,
        "os": dev.os,
        "os_version": dev.os_version,
        "site": dev.site,
        "loopback": dev.loopback,
        "config_file": dev.config_file,
        "score": score.model_dump() if score else None,
        "findings": [f.model_dump() for f in store.get_findings(device=dev_u)],
        "blast_radius": store.graph.node_blast_radius(dev_u),
        "config_lines": [cl.model_dump() for cl in dev.raw_lines],
    }


@app.get("/api/simulate/link/{link_id}")
def simulate_link_failure(link_id: str) -> dict[str, Any]:
    try:
        return store.simulate_link_failure(link_id).model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/assistant/ask", response_model=AssistantResponse)
def ask_assistant(req: AssistantRequest) -> AssistantResponse:
    try:
        return assistant.ask(req.question)
    except AssistantUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


FRONTEND_NOT_BUILT = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>MetroLink Network Compliance Audit</title></head>
<body style="font: 15px/1.5 system-ui, sans-serif; max-width: 40rem; margin: 4rem auto; padding: 0 1rem">
<h1 style="font-size: 1.2rem">MetroLink: the dashboard hasn't been built yet</h1>
<p>The API is running. Build the React app once, then reload this page:</p>
<pre style="background: #f3f3f3; padding: 0.75rem 1rem; border-radius: 8px">cd frontend
npm ci
npm run build</pre>
<p>For live reloading instead, run <code>npm run dev</code> in <code>frontend/</code> and open the URL it prints.</p>
</body>
</html>
"""


@app.get("/", include_in_schema=False)
def serve_index() -> Response:
    index = FRONTEND_DIST / "index.html"
    if index.is_file():
        # Revalidate on every load so a rebuild never leaves a stale page pointing at deleted bundles.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return HTMLResponse(FRONTEND_NOT_BUILT, status_code=503)


# Hashed JS/CSS bundles from the Vite build. check_dir=False lets the API start before the
# frontend is built; "/" explains what to do in that case.
app.mount(
    "/assets",
    StaticFiles(directory=FRONTEND_DIST / "assets", check_dir=False),
    name="assets",
)
