from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class ConfigLine(BaseModel):
    line_number: int
    text: str


class InterfaceConfig(BaseModel):
    name: str
    description: str | None = None
    mtu: int | None = None
    ipv4_address: str | None = None
    line_start: int
    line_end: int
    raw_lines: list[ConfigLine] = Field(default_factory=list)


class IsisInterfaceConfig(BaseModel):
    name: str
    passive: bool = False
    point_to_point: bool = False
    hello_password_keychain: str | None = None
    bfd_fast_detect: bool = False
    ti_lfa: bool = False
    metric: int | None = None
    prefix_sid_index: int | None = None
    line_start: int
    line_end: int
    raw_lines: list[ConfigLine] = Field(default_factory=list)


class BgpNeighborConfig(BaseModel):
    neighbor_ip: str
    remote_as: int | None = None
    description: str | None = None
    is_ebgp: bool = False
    maximum_prefix: int | None = None
    route_policy_in: str | None = None
    route_policy_out: str | None = None
    line_start: int
    line_end: int
    raw_lines: list[ConfigLine] = Field(default_factory=list)


class DeviceModel(BaseModel):
    device: str
    role: Literal["P", "PE"]
    model: str
    os: str
    os_version: str
    site: str
    loopback: str
    config_file: str
    raw_lines: list[ConfigLine] = Field(default_factory=list)

    # Management & security
    telnet_lines: list[ConfigLine] = Field(default_factory=list)
    ssh_v2_lines: list[ConfigLine] = Field(default_factory=list)
    tacacs_servers: list[str] = Field(default_factory=list)
    tacacs_groups: list[str] = Field(default_factory=list)
    aaa_login_lines: list[ConfigLine] = Field(default_factory=list)
    ntp_servers: list[str] = Field(default_factory=list)
    ntp_lines: list[ConfigLine] = Field(default_factory=list)
    syslog_servers: list[str] = Field(default_factory=list)
    syslog_lines: list[ConfigLine] = Field(default_factory=list)
    key_chains: dict[str, list[ConfigLine]] = Field(default_factory=dict)

    # Interfaces & routing
    interfaces: dict[str, InterfaceConfig] = Field(default_factory=dict)
    isis_process: str | None = None
    isis_lsp_password_lines: list[ConfigLine] = Field(default_factory=list)
    isis_interfaces: dict[str, IsisInterfaceConfig] = Field(default_factory=dict)
    bgp_local_as: int | None = None
    bgp_neighbors: list[BgpNeighborConfig] = Field(default_factory=list)


class LinkModel(BaseModel):
    link_id: str
    device_a: str
    interface_a: str
    device_b: str
    interface_b: str
    igp_metric: int
    capacity_gbps: int


class EvidenceItem(BaseModel):
    device: str
    config_file: str
    line_numbers: list[int] = Field(default_factory=list)
    lines: list[str] = Field(default_factory=list)
    note: str | None = None


class Finding(BaseModel):
    finding_id: str
    rule_id: str
    rule_name: str
    severity: Literal["critical", "high", "medium", "low"]
    severity_weight: int
    scope: Literal["device", "network"]
    affected_devices: list[str]
    link_id: str | None = None
    summary: str
    why: str
    remediation_hint: str
    evidence: list[EvidenceItem] = Field(default_factory=list)


class Advisory(BaseModel):
    advisory_id: str
    title: str
    severity: Literal["high", "medium", "low"]
    affected_devices: list[str]
    summary: str
    recommendation: str
    evidence: list[EvidenceItem] = Field(default_factory=list)


class DeviceRiskScore(BaseModel):
    device: str
    role: str
    site: str
    criticality_multiplier: float
    criticality_rationale: str
    finding_count: int
    raw_risk_score: int
    weighted_risk_score: float
    risk_index: int
    risk_band: Literal["Critical", "High", "Medium", "Low", "Healthy"]
    passed_checks: int
    total_checks: int
    compliance_pct: float


class NetworkSummary(BaseModel):
    total_devices: int
    total_links: int
    total_rules: int
    total_checks: int
    passed_checks: int
    failed_checks: int
    overall_compliance_pct: float
    findings_by_severity: dict[str, int]
    advisory_count: int
    highest_risk_device: str | None
    scoring_formula: dict[str, Any]


class PathChange(BaseModel):
    source: str
    target: str
    before_path: list[str]
    before_cost: int
    after_path: list[str] | None
    after_cost: int | None
    status: Literal["rerouted", "disconnected"]
    cost_delta: int | None


class WhatIfResult(BaseModel):
    failed_link_id: str
    device_a: str
    device_b: str
    affected_pair_count: int
    disconnected_pair_count: int
    isolated_devices: list[str]
    changes: list[PathChange]


class ToolTrace(BaseModel):
    tool: str
    arguments: dict[str, Any]
    summary: str


class Citation(BaseModel):
    type: Literal["finding", "policy", "config", "topology", "advisory", "inventory"]
    ref: str
    detail: str


class AssistantRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)


class AssistantResponse(BaseModel):
    answer: str
    model: str
    # True when the answer rests on tool results and every reference in it was found in them.
    grounded: bool
    citations: list[Citation] = Field(default_factory=list)
    tool_traces: list[ToolTrace] = Field(default_factory=list)
    # Finding, policy, advisory or config-line references in the answer that no tool returned.
    unverified_refs: list[str] = Field(default_factory=list)
    safety_notice: str = "Read-only assistant: recommendations require human review and are never applied automatically."
