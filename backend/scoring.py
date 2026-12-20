from __future__ import annotations

from typing import Any

from backend.graph import NetworkGraph
from backend.models import Advisory, DeviceModel, DeviceRiskScore, Finding, NetworkSummary


def _criticality_for_device(
    dev: DeviceModel,
    graph: NetworkGraph,
) -> tuple[float, str]:
    """
    Transparent device criticality multiplier:
    - PE (Provider Edge): 1.5x (customer & external internet transit edge)
    - P hub hosting a single-homed PE: 1.4x (core transit + sole uplink for an edge router)
    - Standard P (Provider Core): 1.0x (redundant core transit)
    """
    if dev.role == "PE":
        if graph.degree(dev.device) == 1:
            return 1.6, "Provider Edge (customer & upstream transit) AND single-homed SPOF"
        return 1.5, "Provider Edge (customer-facing & external eBGP transit)"

    # Check if this core router is the sole uplink for any single-homed device
    dependents = [
        n["neighbor"]
        for n in graph.neighbors(dev.device)
        if graph.degree(n["neighbor"]) == 1
    ]
    if dependents:
        return (
            1.4,
            f"Core transit hub and sole uplink for single-homed {', '.join(dependents)}",
        )
    return 1.0, "Redundant core transit router"


def _risk_band(risk_index: int) -> str:
    if risk_index >= 50:
        return "Critical"
    if risk_index >= 25:
        return "High"
    if risk_index >= 10:
        return "Medium"
    if risk_index >= 1:
        return "Low"
    return "Healthy"


def compute_scores(
    devices: dict[str, DeviceModel],
    findings: list[Finding],
    advisories: list[Advisory],
    check_stats: dict[str, dict[str, int]],
    graph: NetworkGraph,
    rules_doc: dict[str, Any],
) -> tuple[list[DeviceRiskScore], NetworkSummary]:
    device_scores: list[DeviceRiskScore] = []

    for dev_name in sorted(devices.keys()):
        dev = devices[dev_name]
        dev_findings = [f for f in findings if dev_name in f.affected_devices]
        raw_risk = sum(f.severity_weight for f in dev_findings)
        mult, rationale = _criticality_for_device(dev, graph)
        weighted = round(raw_risk * mult, 1)
        # Normalize against a 30-point weighted ceiling (~2 critical findings on a PE)
        risk_index = min(100, round((weighted / 30.0) * 100))

        # Device-level check compliance (device rules + network rules touching this device)
        d_total = check_stats[dev_name]["total"]
        d_passed = check_stats[dev_name]["passed"]
        net_failures_touching = sum(
            1 for f in dev_findings if f.scope == "network"
        )
        # Add 1 network-rule check slot per network failure touching this device so compliance reflects it
        effective_total = d_total + net_failures_touching
        compliance_pct = round((d_passed / effective_total) * 100, 1) if effective_total else 100.0

        device_scores.append(
            DeviceRiskScore(
                device=dev_name,
                role=dev.role,
                site=dev.site,
                criticality_multiplier=mult,
                criticality_rationale=rationale,
                finding_count=len(dev_findings),
                raw_risk_score=raw_risk,
                weighted_risk_score=weighted,
                risk_index=risk_index,
                risk_band=_risk_band(risk_index),
                passed_checks=d_passed,
                total_checks=effective_total,
                compliance_pct=compliance_pct,
            )
        )

    # Sort highest risk first
    device_scores.sort(key=lambda s: (-s.weighted_risk_score, s.device))

    total_checks = sum(v["total"] for v in check_stats.values())
    passed_checks = sum(v["passed"] for v in check_stats.values())
    failed_checks = total_checks - passed_checks
    overall_compliance = round((passed_checks / total_checks) * 100, 1) if total_checks else 100.0

    sev_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        sev_counts[f.severity] += 1

    highest = device_scores[0].device if device_scores and device_scores[0].weighted_risk_score > 0 else None

    summary = NetworkSummary(
        total_devices=len(devices),
        total_links=len(graph.links),
        total_rules=len(rules_doc["rules"]),
        total_checks=total_checks,
        passed_checks=passed_checks,
        failed_checks=failed_checks,
        overall_compliance_pct=overall_compliance,
        findings_by_severity=sev_counts,
        advisory_count=len(advisories),
        highest_risk_device=highest,
        scoring_formula={
            "severity_weights": rules_doc["severity_weights"],
            "device_criticality": {
                "PE (single-homed SPOF)": 1.6,
                "PE (dual-homed edge)": 1.5,
                "P (sole uplink for single-homed PE)": 1.4,
                "P (redundant core)": 1.0,
            },
            "weighted_risk": "sum(severity_weight of findings affecting device) * criticality_multiplier",
            "risk_index_0_to_100": "min(100, round((weighted_risk / 30.0) * 100))",
            "overall_compliance_pct": "passed_checks / total_applicable_checks * 100",
        },
    )

    return device_scores, summary
