export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

export function fmtScore(value: number): string {
  return value.toFixed(1)
}

export function fmtPct(value: number): string {
  return `${Number.isInteger(value) ? value : value.toFixed(1)}%`
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`
}

/** "line 25", "lines 68–75", or "lines 42, 44" for non-contiguous evidence. */
export function lineLabel(lineNumbers: number[]): string {
  if (lineNumbers.length === 0) return 'not configured'
  if (lineNumbers.length === 1) return `line ${lineNumbers[0]}`
  const contiguous = lineNumbers.every((n, i) => i === 0 || n === lineNumbers[i - 1] + 1)
  return contiguous
    ? `lines ${lineNumbers[0]}–${lineNumbers[lineNumbers.length - 1]}`
    : `lines ${lineNumbers.join(', ')}`
}
