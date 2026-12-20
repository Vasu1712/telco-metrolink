import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { getDevice, loadAudit, simulateLinkCut } from './api'
import { AdvisoriesTab, advisoryFocus } from './components/AdvisoriesTab'
import { AssistantTab } from './components/AssistantTab'
import { DeviceCard } from './components/DeviceCard'
import { DevicesTab } from './components/DevicesTab'
import { FindingsTab, findingFocus, type ScopeFilter } from './components/FindingsTab'
import { Header } from './components/Header'
import { NetworkMap } from './components/NetworkMap'
import { WhatIfCard } from './components/WhatIfCard'
import { errorMessage } from './format'
import { useCachedFetch } from './hooks'
import { worstSeverity, type Level } from './severity'
import type { AuditData, Citation, Focus, Severity } from './types'

type Tab = 'findings' | 'advisories' | 'devices' | 'assistant'

export default function App() {
  const [data, setData] = useState<AuditData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    loadAudit(controller.signal).then(setData, (e) => {
      if (!controller.signal.aborted) setError(errorMessage(e))
    })
    return () => controller.abort()
  }, [attempt])

  if (error) {
    return (
      <div className="boot" role="alert">
        <h1>Couldn&apos;t load the audit</h1>
        <p>{error}</p>
        <p className="muted">
          Check that the API is running, for example with <code>uvicorn backend.app:app --port 8000</code>.
        </p>
        <button
          type="button"
          className="primary-button"
          onClick={() => {
            setError(null)
            setAttempt((n) => n + 1)
          }}
        >
          Try again
        </button>
      </div>
    )
  }
  if (!data) {
    return (
      <div className="boot" role="status">
        Loading audit…
      </div>
    )
  }
  return <Dashboard data={data} />
}

function Dashboard({ data }: { data: AuditData }) {
  const { topology, findings, advisories, scores, summary } = data
  const [selectedDevice, setSelectedDevice] = useState<string | null>(null)
  const [cutLink, setCutLink] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('findings')
  const [severity, setSeverity] = useState<Severity | ''>('')
  const [scope, setScope] = useState<ScopeFilter>('')
  const [openFinding, setOpenFinding] = useState<string | null>(null)
  const [openAdvisory, setOpenAdvisory] = useState<string | null>(null)
  const [hoverFocus, setHoverFocus] = useState<Focus | null>(null)

  const simulation = useCachedFetch(cutLink, simulateLinkCut)
  const deviceDetail = useCachedFetch(selectedDevice, getDevice)

  const nodeIds = useMemo(() => new Set(topology.nodes.map((n) => n.id)), [topology.nodes])
  const findingsById = useMemo(() => new Map(findings.map((f) => [f.finding_id, f])), [findings])
  const linkSeverity = useMemo(() => {
    const result = new Map<string, Level>()
    for (const edge of topology.edges) {
      const severities = edge.finding_ids.flatMap((id) => findingsById.get(id)?.severity ?? [])
      const worst = worstSeverity(severities)
      if (worst) result.set(edge.id, worst)
    }
    return result
  }, [topology.edges, findingsById])
  const linkByPair = useMemo(() => {
    const result = new Map<string, string>()
    for (const edge of topology.edges) {
      result.set(`${edge.source}|${edge.target}`, edge.id)
      result.set(`${edge.target}|${edge.source}`, edge.id)
    }
    return result
  }, [topology.edges])
  const isolated = useMemo(() => new Set(simulation.data?.isolated_devices ?? []), [simulation.data])

  const toggleDevice = useCallback((id: string) => setSelectedDevice((current) => (current === id ? null : id)), [])
  const toggleCut = useCallback((id: string) => setCutLink((current) => (current === id ? null : id)), [])

  const incidentLinks = (id: string) => topology.edges.filter((e) => e.source === id || e.target === id)
  const deviceFocus = (id: string): Focus => {
    const links = incidentLinks(id)
    return {
      devices: [id, ...links.map((e) => (e.source === id ? e.target : e.source))],
      links: links.map((e) => e.id),
    }
  }
  const pathFocus = (path: string[]): Focus => ({
    devices: path,
    links: path.slice(1).flatMap((to, i) => linkByPair.get(`${path[i]}|${to}`) ?? []),
  })

  // The map emphasizes, in priority order: what the pointer is over, the open finding or
  // advisory on the visible tab, then the selected router and its neighbors.
  const openFindingItem = openFinding ? findingsById.get(openFinding) : undefined
  const openAdvisoryItem = advisories.find((a) => a.advisory_id === openAdvisory)
  const focus: Focus | null =
    hoverFocus ??
    (tab === 'findings' && openFindingItem ? findingFocus(openFindingItem) : null) ??
    (tab === 'advisories' && openAdvisoryItem ? advisoryFocus(openAdvisoryItem) : null) ??
    (selectedDevice ? deviceFocus(selectedDevice) : null)

  const scopedFindings = selectedDevice ? findings.filter((f) => f.affected_devices.includes(selectedDevice)) : findings
  const scopedAdvisories = selectedDevice
    ? advisories.filter((a) => a.affected_devices.includes(selectedDevice))
    : advisories

  // Escape clears the selected router first, then the what-if cut.
  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== 'Escape') return
      if (event.target instanceof Element && event.target.closest('input, select, textarea')) return
      if (selectedDevice) setSelectedDevice(null)
      else if (cutLink) setCutLink(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selectedDevice, cutLink])

  const changeTab = (next: Tab) => {
    setHoverFocus(null)
    setTab(next)
  }

  const resolveCitation = useCallback(
    (citation: Citation): (() => void) | null => {
      if (citation.type === 'finding') {
        const id = /F-\d+/.exec(citation.ref)?.[0]
        const finding = id ? findingsById.get(id) : undefined
        if (!id || !finding) return null
        return () => {
          setTab('findings')
          setSeverity('')
          setScope('')
          setOpenFinding(id)
          setSelectedDevice((current) => (current && !finding.affected_devices.includes(current) ? null : current))
        }
      }
      if (citation.type === 'advisory') {
        const id = /ADV-[A-Z0-9-]+/.exec(citation.ref)?.[0]
        const advisory = advisories.find((a) => a.advisory_id === id)
        if (!advisory) return null
        return () => {
          setTab('advisories')
          setOpenAdvisory(advisory.advisory_id)
          setSelectedDevice((current) => (current && !advisory.affected_devices.includes(current) ? null : current))
        }
      }
      if (citation.type === 'config' || citation.type === 'inventory') {
        const device = /^([\w-]+)\.txt\b/.exec(citation.ref)?.[1] ?? /\(([\w-]+)\)/.exec(citation.ref)?.[1]
        if (!device || !nodeIds.has(device)) return null
        return () => setSelectedDevice(device)
      }
      return null
    },
    [findingsById, advisories, nodeIds],
  )

  const selectedNode = topology.nodes.find((n) => n.id === selectedDevice)
  const tabs: { id: Tab; label: string; count?: number }[] = [
    { id: 'findings', label: 'Findings', count: scopedFindings.length },
    { id: 'advisories', label: 'Advisories', count: scopedAdvisories.length },
    { id: 'devices', label: 'Devices', count: scores.length },
    { id: 'assistant', label: 'Assistant' },
  ]

  return (
    <div className="app">
      <Header data={data} onShowDevice={setSelectedDevice} />
      <main className="main">
        <NetworkMap
          topology={topology}
          findingsById={findingsById}
          linkSeverity={linkSeverity}
          selectedDevice={selectedDevice}
          cutLink={cutLink}
          isolated={isolated}
          focus={focus}
          onSelectDevice={toggleDevice}
          onCutLink={toggleCut}
        >
          <WhatIfCard
            edges={topology.edges}
            cutLink={cutLink}
            result={simulation.data}
            loading={simulation.loading}
            error={simulation.error}
            onCut={setCutLink}
            onHoverPath={(path) => setHoverFocus(path ? pathFocus(path) : null)}
          />
        </NetworkMap>

        <aside className="panel" aria-label="Audit details">
          {selectedNode && (
            <DeviceCard
              node={selectedNode}
              score={scores.find((s) => s.device === selectedNode.id)}
              links={incidentLinks(selectedNode.id)}
              detail={deviceDetail.data}
              detailError={deviceDetail.error}
              onClose={() => setSelectedDevice(null)}
            />
          )}
          <Tabs tabs={tabs} active={tab} onChange={changeTab} />
          <div className="panel-body">
            <TabPanel id="findings" active={tab}>
              <FindingsTab
                findings={scopedFindings}
                deviceFilter={selectedDevice}
                severity={severity}
                scope={scope}
                expanded={openFinding}
                onSeverity={setSeverity}
                onScope={setScope}
                onToggle={(id) => setOpenFinding((current) => (current === id ? null : id))}
                onHover={setHoverFocus}
              />
            </TabPanel>
            <TabPanel id="advisories" active={tab}>
              <AdvisoriesTab
                advisories={scopedAdvisories}
                deviceFilter={selectedDevice}
                expanded={openAdvisory}
                onToggle={(id) => setOpenAdvisory((current) => (current === id ? null : id))}
                onHover={setHoverFocus}
              />
            </TabPanel>
            <TabPanel id="devices" active={tab}>
              <DevicesTab
                scores={scores}
                edges={topology.edges}
                linkSeverity={linkSeverity}
                summary={summary}
                selectedDevice={selectedDevice}
                cutLink={cutLink}
                onSelectDevice={toggleDevice}
                onCutLink={toggleCut}
                onHover={setHoverFocus}
              />
            </TabPanel>
            {/* Kept mounted while hidden so the conversation survives tab switches. */}
            <TabPanel id="assistant" active={tab} className="tabpanel-chat">
              <AssistantTab status={data.health.assistant} resolveCitation={resolveCitation} />
            </TabPanel>
          </div>
        </aside>
      </main>
    </div>
  )
}

function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: { id: Tab; label: string; count?: number }[]
  active: Tab
  onChange: (tab: Tab) => void
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const onKeyDown = (event: KeyboardEvent, index: number) => {
    const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (!delta) return
    event.preventDefault()
    const next = (index + delta + tabs.length) % tabs.length
    onChange(tabs[next].id)
    refs.current[next]?.focus()
  }
  return (
    <div className="tabs" role="tablist" aria-label="Audit details">
      {tabs.map((tab, index) => (
        <button
          key={tab.id}
          ref={(el) => {
            refs.current[index] = el
          }}
          id={`tab-${tab.id}`}
          type="button"
          role="tab"
          className="tab"
          aria-selected={active === tab.id}
          aria-controls={`panel-${tab.id}`}
          tabIndex={active === tab.id ? 0 : -1}
          onClick={() => onChange(tab.id)}
          onKeyDown={(event) => onKeyDown(event, index)}
        >
          {tab.label}
          {tab.count !== undefined && <span className="tab-count">{tab.count}</span>}
        </button>
      ))}
    </div>
  )
}

function TabPanel({
  id,
  active,
  className,
  children,
}: {
  id: Tab
  active: Tab
  className?: string
  children: ReactNode
}) {
  return (
    <div
      role="tabpanel"
      id={`panel-${id}`}
      aria-labelledby={`tab-${id}`}
      hidden={active !== id}
      className={className ? `tabpanel ${className}` : 'tabpanel'}
    >
      {children}
    </div>
  )
}
