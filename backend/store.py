from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.graph import NetworkGraph
from backend.models import (
    Advisory,
    DeviceModel,
    DeviceRiskScore,
    Finding,
    LinkModel,
    NetworkSummary,
    WhatIfResult,
)
from backend.parser import load_network_data
from backend.rule_engine import detect_advisories, evaluate_rules
from backend.scoring import compute_scores


class AuditStore:
    """In-memory structured repository for MetroLink network state and audit results."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.devices: dict[str, DeviceModel] = {}
        self.links: list[LinkModel] = []
        self.rules_doc: dict[str, Any] = {}
        self.graph: NetworkGraph
        self.findings: list[Finding] = []
        self.advisories: list[Advisory] = []
        self.device_scores: list[DeviceRiskScore] = []
        self.summary: NetworkSummary
        self.reload()

    def reload(self) -> None:
        self.devices, self.links, self.rules_doc = load_network_data(self.data_dir)
        self.graph = NetworkGraph(self.devices, self.links)
        self.findings, check_stats = evaluate_rules(
            self.devices, self.links, self.rules_doc
        )
        self.advisories = detect_advisories(self.devices, self.graph)
        self.device_scores, self.summary = compute_scores(
            self.devices,
            self.findings,
            self.advisories,
            check_stats,
            self.graph,
            self.rules_doc,
        )

    def get_findings(
        self,
        device: str | None = None,
        severity: str | None = None,
        rule_id: str | None = None,
        scope: str | None = None,
    ) -> list[Finding]:
        results = self.findings
        if device:
            dev_u = device.upper()
            results = [f for f in results if dev_u in f.affected_devices]
        if severity:
            sev_l = severity.lower()
            results = [f for f in results if f.severity == sev_l]
        if rule_id:
            rid_u = rule_id.upper()
            results = [f for f in results if f.rule_id == rid_u]
        if scope:
            results = [f for f in results if f.scope == scope.lower()]
        return results

    def get_device_score(self, device: str) -> DeviceRiskScore | None:
        dev_u = device.upper()
        return next((s for s in self.device_scores if s.device == dev_u), None)

    def get_devices_by_site(self, site: str) -> list[dict[str, Any]]:
        site_l = site.strip().lower()
        matches = []
        for dev in sorted(self.devices.values(), key=lambda d: d.device):
            if dev.site.lower() == site_l:
                score = self.get_device_score(dev.device)
                matches.append(
                    {
                        "device": dev.device,
                        "role": dev.role,
                        "model": dev.model,
                        "os_version": dev.os_version,
                        "site": dev.site,
                        "loopback": dev.loopback,
                        "risk_band": score.risk_band if score else "Unknown",
                        "weighted_risk_score": score.weighted_risk_score if score else 0.0,
                    }
                )
        return matches

    def get_topology_payload(self) -> dict[str, Any]:
        score_map = {s.device: s for s in self.device_scores}
        link_findings: dict[str, list[str]] = {}
        for f in self.findings:
            if f.link_id:
                link_findings.setdefault(f.link_id, []).append(f.finding_id)

        nodes = []
        for dev_name, dev in sorted(self.devices.items()):
            sc = score_map[dev_name]
            nodes.append(
                {
                    "id": dev.device,
                    "role": dev.role,
                    "model": dev.model,
                    "os_version": dev.os_version,
                    "site": dev.site,
                    "loopback": dev.loopback,
                    "degree": self.graph.degree(dev.device),
                    "is_spof": self.graph.degree(dev.device) == 1,
                    "finding_count": sc.finding_count,
                    "weighted_risk_score": sc.weighted_risk_score,
                    "risk_index": sc.risk_index,
                    "risk_band": sc.risk_band,
                    "compliance_pct": sc.compliance_pct,
                }
            )

        edges = []
        for link in self.links:
            if_a = self.devices[link.device_a].interfaces.get(link.interface_a)
            if_b = self.devices[link.device_b].interfaces.get(link.interface_b)
            edges.append(
                {
                    "id": link.link_id,
                    "source": link.device_a,
                    "target": link.device_b,
                    "interface_a": link.interface_a,
                    "interface_b": link.interface_b,
                    "mtu_a": if_a.mtu if if_a else None,
                    "mtu_b": if_b.mtu if if_b else None,
                    "igp_metric": link.igp_metric,
                    "capacity_gbps": link.capacity_gbps,
                    "finding_ids": link_findings.get(link.link_id, []),
                    "has_issue": link.link_id in link_findings,
                }
            )
        return {"nodes": nodes, "edges": edges}

    def simulate_link_failure(self, link_id: str) -> WhatIfResult:
        return self.graph.simulate_link_failure(link_id.upper())
