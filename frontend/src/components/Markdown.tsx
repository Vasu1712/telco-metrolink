import type { ReactNode } from 'react'

// Renders the small Markdown subset the assistant emits (paragraphs, nested lists, code fences,
// `code`, **bold**, *italic*) as React elements, so answer text is never injected as HTML.

interface ListItem {
  text: string
  children: ListBlock | null
}
interface ListBlock {
  kind: 'list'
  ordered: boolean
  items: ListItem[]
}
type Block = { kind: 'p'; lines: string[] } | { kind: 'code'; text: string } | ListBlock

const LIST_ITEM = /^(\s*)([-*]|\d+[.)])\s+(.*)$/

export function parseMarkdown(source: string): Block[] {
  const lines = source.replace(/\r\n?/g, '\n').split('\n')
  const blocks: Block[] = []
  let paragraph: string[] | null = null
  let lists: { indent: number; list: ListBlock }[] = []

  const endParagraph = () => {
    if (paragraph) blocks.push({ kind: 'p', lines: paragraph })
    paragraph = null
  }

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    if (line.trimStart().startsWith('```')) {
      endParagraph()
      lists = []
      const body: string[] = []
      for (i++; i < lines.length && !lines[i].trimStart().startsWith('```'); i++) body.push(lines[i])
      blocks.push({ kind: 'code', text: body.join('\n') })
      continue
    }

    const match = LIST_ITEM.exec(line)
    if (match) {
      endParagraph()
      const indent = match[1].length
      const item: ListItem = { text: match[3], children: null }
      while (lists.length > 0 && lists[lists.length - 1].indent > indent) lists.pop()
      const top = lists[lists.length - 1]
      if (top && indent === top.indent) {
        top.list.items.push(item)
      } else {
        const list: ListBlock = { kind: 'list', ordered: /\d/.test(match[2]), items: [item] }
        const parent = top?.list.items[top.list.items.length - 1]
        if (parent) parent.children = list
        else blocks.push(list)
        lists.push({ indent, list })
      }
      continue
    }

    lists = []
    if (line.trim() === '') endParagraph()
    else (paragraph ??= []).push(line)
  }
  endParagraph()
  return blocks
}

const INLINE = /`([^`]+)`|\*\*([^*]+)\*\*|\*([^*\s][^*]*)\*/g

function renderInline(text: string): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  let key = 0
  for (const match of text.matchAll(INLINE)) {
    const index = match.index ?? 0
    if (index > last) out.push(text.slice(last, index))
    if (match[1] !== undefined) out.push(<code key={key++}>{match[1]}</code>)
    else if (match[2] !== undefined) out.push(<strong key={key++}>{renderInline(match[2])}</strong>)
    else out.push(<em key={key++}>{match[3]}</em>)
    last = index + match[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

function renderList(list: ListBlock, key: number): ReactNode {
  const items = list.items.map((item, i) => (
    <li key={i}>
      {renderInline(item.text)}
      {item.children && renderList(item.children, 0)}
    </li>
  ))
  return list.ordered ? <ol key={key}>{items}</ol> : <ul key={key}>{items}</ul>
}

export function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      {parseMarkdown(text).map((block, i) => {
        if (block.kind === 'code') {
          return (
            <pre key={i} className="code">
              <code>{block.text}</code>
            </pre>
          )
        }
        if (block.kind === 'list') return renderList(block, i)
        return (
          <p key={i}>
            {block.lines.map((line, j) => (
              <span key={j}>
                {j > 0 && <br />}
                {renderInline(line)}
              </span>
            ))}
          </p>
        )
      })}
    </div>
  )
}
