// Shapes returned by the FastAPI backend (see backend/models.py and backend/store.py).

export type Severity = 'critical' | 'high' | 'medium' | 'low'
export type RiskBand = 'Critical' | 'High' | 'Medium' | 'Low' | 'Healthy'

/** Whether the local model behind the assistant can answer (Ollama running, model pulled). */
export interface AssistantStatus {
  model: string
  ready: boolean
  problem: string | null
}

export interface Health {
  status: string
  devices: number
  links: number
  assistant: AssistantStatus
}

export interface Summary {
  total_devices: number
  total_links: number
  total_rules: number
  total_checks: number
  passed_checks: number
  failed_checks: number
  overall_compliance_pct: number
  findings_by_severity: Record<Severity, number>
  advisory_count: number
  highest_risk_device: string | null
  scoring_formula: {
    severity_weights: Record<Severity, number>
    device_criticality: Record<string, number>
    weighted_risk: string
    risk_index_0_to_100: string
    overall_compliance_pct: string
  }
}

export interface DeviceScore {
  device: string
  role: string
  site: string
  criticality_multiplier: number
  criticality_rationale: string
  finding_count: number
  raw_risk_score: number
  weighted_risk_score: number
  risk_index: number
  risk_band: RiskBand
  passed_checks: number
  total_checks: number
  compliance_pct: number
}

export interface Evidence {
  device: string
  config_file: string
  line_numbers: number[]
  lines: string[]
  note: string | null
}

export interface Finding {
  finding_id: string
  rule_id: string
  rule_name: string
  severity: Severity
  severity_weight: number
  scope: 'device' | 'network'
  affected_devices: string[]
  link_id: string | null
  summary: string
  why: string
  remediation_hint: string
  evidence: Evidence[]
}

export interface Advisory {
  advisory_id: string
  title: string
  severity: Severity
  affected_devices: string[]
  summary: string
  recommendation: string
  evidence: Evidence[]
}

export interface TopoNode {
  id: string
  role: string
  model: string
  os_version: string
  site: string
  loopback: string
  degree: number
  is_spof: boolean
  finding_count: number
  weighted_risk_score: number
  risk_index: number
  risk_band: RiskBand
  compliance_pct: number
}

export interface TopoEdge {
  id: string
  source: string
  target: string
  interface_a: string
  interface_b: string
  mtu_a: number | null
  mtu_b: number | null
  igp_metric: number
  capacity_gbps: number
  finding_ids: string[]
  has_issue: boolean
}

export interface Topology {
  nodes: TopoNode[]
  edges: TopoEdge[]
}

export interface PathChange {
  source: string
  target: string
  before_path: string[]
  before_cost: number
  after_path: string[] | null
  after_cost: number | null
  status: 'rerouted' | 'disconnected'
  cost_delta: number | null
}

export interface WhatIfResult {
  failed_link_id: string
  device_a: string
  device_b: string
  affected_pair_count: number
  disconnected_pair_count: number
  isolated_devices: string[]
  changes: PathChange[]
}

export interface DeviceDetail {
  device: string
  role: string
  model: string
  os: string
  os_version: string
  site: string
  loopback: string
  config_file: string
  blast_radius: {
    device: string
    affected_link_ids: string[]
    isolated_other_devices: string[]
  }
}

export interface Citation {
  type: 'finding' | 'policy' | 'config' | 'topology' | 'advisory' | 'inventory'
  ref: string
  detail: string
}

export interface ToolTrace {
  tool: string
  arguments: Record<string, unknown>
  summary: string
}

export interface AssistantReply {
  answer: string
  model: string
  /** True when the answer rests on tool results and every reference in it was found in them. */
  grounded: boolean
  citations: Citation[]
  tool_traces: ToolTrace[]
  /** Finding, policy, advisory or config-line references in the answer that no tool returned. */
  unverified_refs: string[]
  safety_notice: string
}

export interface AuditData {
  health: Health
  summary: Summary
  scores: DeviceScore[]
  findings: Finding[]
  advisories: Advisory[]
  topology: Topology
}

/** Routers and links the map should emphasize; everything else is dimmed. */
export interface Focus {
  devices: string[]
  links: string[]
}
