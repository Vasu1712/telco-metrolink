import { useState, useSyncExternalStore } from 'react'

export type Theme = 'light' | 'dark'

// index.html reads the same key to apply a saved theme before the first paint.
const STORAGE_KEY = 'metrolink-theme'
const DARK_QUERY = '(prefers-color-scheme: dark)'

function savedTheme(): Theme | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return value === 'light' || value === 'dark' ? value : null
  } catch {
    return null // Storage can be blocked; fall back to the OS setting.
  }
}

function subscribeToSystem(onChange: () => void) {
  const query = window.matchMedia(DARK_QUERY)
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

/** The theme in use: the one picked with the toggle, otherwise the OS setting. */
export function useTheme(): [Theme, (theme: Theme) => void] {
  const systemDark = useSyncExternalStore(subscribeToSystem, () => window.matchMedia(DARK_QUERY).matches)
  const [picked, setPicked] = useState<Theme | null>(savedTheme)

  const pick = (theme: Theme) => {
    // styles.css switches every color token on this attribute.
    document.documentElement.dataset.theme = theme
    setPicked(theme)
    try {
      localStorage.setItem(STORAGE_KEY, theme)
    } catch {
      // Not remembered across reloads, but still applied now.
    }
  }

  return [picked ?? (systemDark ? 'dark' : 'light'), pick]
}
