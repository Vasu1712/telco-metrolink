import { LEVEL_LABEL, type Level } from '../severity'

// Status color is never shown alone: each level also has its own shape and a text label,
// so critical/healthy and high/medium stay distinguishable for color-blind readers.

export function GlyphShape({ level }: { level: Level }) {
  switch (level) {
    case 'critical':
      return <path d="M5 .5 9.5 5 5 9.5 .5 5Z" />
    case 'high':
      return <path d="M5 .9 9.6 9.1H.4Z" />
    case 'medium':
      return <rect x="1" y="1" width="8" height="8" rx="1.2" />
    case 'low':
      return <circle cx="5" cy="5" r="4.2" />
    case 'ok':
      return <path className="glyph-check" d="M1.4 5.3 3.9 7.8 8.7 2.3" />
  }
}

export function StatusGlyph({ level, size = 10 }: { level: Level; size?: number }) {
  return (
    <svg
      className={`glyph lvl-${level}`}
      width={size}
      height={size}
      viewBox="0 0 10 10"
      aria-hidden="true"
      focusable="false"
    >
      <GlyphShape level={level} />
    </svg>
  )
}

export function StatusTag({ level, label }: { level: Level; label?: string }) {
  return (
    <span className="status-tag">
      <StatusGlyph level={level} />
      {label ?? LEVEL_LABEL[level]}
    </span>
  )
}
