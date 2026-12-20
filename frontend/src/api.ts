import type {
  Advisory,
  AssistantReply,
  AuditData,
  DeviceDetail,
  DeviceScore,
  Finding,
  Health,
  Summary,
  Topology,
  WhatIfResult,
} from './types'

async function readError(res: Response): Promise<string> {
  try {
    const body = await res.json()
    if (typeof body?.detail === 'string') return body.detail
  } catch {
    // Not JSON: fall through to the status line.
  }
  return `${res.status} ${res.statusText}`.trim()
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { ...init, headers: { Accept: 'application/json', ...init?.headers } })
  if (!res.ok) throw new Error(await readError(res))
  return (await res.json()) as T
}

export async function loadAudit(signal?: AbortSignal): Promise<AuditData> {
  const [health, summary, scores, findings, advisories, topology] = await Promise.all([
    request<Health>('/api/health', { signal }),
    request<Summary>('/api/summary', { signal }),
    request<DeviceScore[]>('/api/scores', { signal }),
    request<Finding[]>('/api/findings', { signal }),
    request<Advisory[]>('/api/advisories', { signal }),
    request<Topology>('/api/topology', { signal }),
  ])
  return { health, summary, scores, findings, advisories, topology }
}

export function simulateLinkCut(linkId: string, signal: AbortSignal): Promise<WhatIfResult> {
  return request<WhatIfResult>(`/api/simulate/link/${encodeURIComponent(linkId)}`, { signal })
}

export function getDevice(deviceId: string, signal: AbortSignal): Promise<DeviceDetail> {
  return request<DeviceDetail>(`/api/devices/${encodeURIComponent(deviceId)}`, { signal })
}

export function askAssistant(question: string): Promise<AssistantReply> {
  return request<AssistantReply>('/api/assistant/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
}
