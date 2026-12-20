import { lineLabel } from '../format'
import type { Evidence } from '../types'

export function EvidenceList({ evidence }: { evidence: Evidence[] }) {
  return (
    <div className="evidence-list">
      {evidence.map((item, i) => (
        <EvidenceBlock key={`${item.config_file}-${i}`} evidence={item} />
      ))}
    </div>
  )
}

function EvidenceBlock({ evidence }: { evidence: Evidence }) {
  // Line numbers line up one-to-one with lines; if they don't, show the lines unnumbered.
  const numbered = evidence.line_numbers.length === evidence.lines.length
  return (
    <figure className="evidence">
      <figcaption>
        <span className="mono">{evidence.config_file}</span> · {lineLabel(evidence.line_numbers)}
      </figcaption>
      {evidence.lines.length > 0 && (
        <pre className="code">
          <code>
            {evidence.lines.map((line, i) => (
              <span className="code-line" key={i}>
                {numbered && <span className="ln">{evidence.line_numbers[i]}</span>}
                {line}
              </span>
            ))}
          </code>
        </pre>
      )}
      {evidence.note && <p className="evidence-note">{evidence.note}</p>}
    </figure>
  )
}
