import type { RiskBand, Severity } from './types'

/** A status level: the four finding severities plus "ok" for a healthy router. */
export type Level = Severity | 'ok'

export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low']

export const LEVEL_LABEL: Record<Level, string> = {
  critical: 'Critical',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  ok: 'Healthy',
}

export function bandLevel(band: RiskBand): Level {
  return band === 'Healthy' ? 'ok' : (band.toLowerCase() as Severity)
}

/** 0 is the most severe. */
export function severityRank(severity: Severity): number {
  return SEVERITIES.indexOf(severity)
}

export function worstSeverity(severities: Severity[]): Severity | null {
  return severities.reduce<Severity | null>(
    (worst, s) => (worst === null || severityRank(s) < severityRank(worst) ? s : worst),
    null,
  )
}

export function roleName(role: string): string {
  if (role === 'PE') return 'Provider edge'
  if (role === 'P') return 'Core'
  return role
}
