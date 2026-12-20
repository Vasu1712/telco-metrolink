import { useEffect, useRef, useState, type FormEvent } from 'react'
import { askAssistant } from '../api'
import { errorMessage } from '../format'
import type { AssistantReply, AssistantStatus, Citation, ToolTrace } from '../types'
import { Markdown } from './Markdown'
import { StatusTag } from './Status'

const SUGGESTIONS = [
  'Which devices are non-compliant, and what should I fix first?',
  'Why is the TI-LFA finding risky?',
  "What's connected to P2, and which links would be affected if it failed?",
  'Show me the config lines that caused the finding on PE1.',
  'Which devices are in Chennai?',
  'What happens if link L7 fails?',
  'What other risks exist beyond the 10 rules?',
]

type Message =
  | { id: number; role: 'user'; text: string }
  | { id: number; role: 'assistant'; reply: AssistantReply }
  | { id: number; role: 'error'; text: string }

type NewMessage = Message extends infer M ? (M extends Message ? Omit<M, 'id'> : never) : never

interface AssistantTabProps {
  /** The local model and whether it could answer when the page loaded. */
  status: AssistantStatus
  /** Returns a handler that shows the cited item on the page, or null if it can't be shown. */
  resolveCitation: (citation: Citation) => (() => void) | null
}

export function AssistantTab({ status, resolveCitation }: AssistantTabProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [pending, setPending] = useState(false)
  const [showSuggestions, setShowSuggestions] = useState(true)
  const logRef = useRef<HTMLDivElement>(null)
  const nextId = useRef(1)

  useEffect(() => {
    const log = logRef.current
    if (log) log.scrollTop = log.scrollHeight
  }, [messages, pending])

  const append = (message: NewMessage) => {
    const id = nextId.current++
    setMessages((list) => [...list, { ...message, id }])
  }

  async function ask(raw: string) {
    const question = raw.trim()
    if (!question || pending) return
    setInput('')
    setShowSuggestions(false)
    setPending(true)
    append({ role: 'user', text: question })
    try {
      append({ role: 'assistant', reply: await askAssistant(question) })
    } catch (error) {
      append({ role: 'error', text: errorMessage(error) })
    } finally {
      setPending(false)
    }
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    void ask(input)
  }

  return (
    <div className="chat">
      <div className="chat-log" ref={logRef} aria-live="polite">
        {messages.length === 0 && (
          <p className="chat-intro">
            Ask about findings, policies, config lines, sites, or what fails when a router or link goes down. A
            local model looks things up in the policies, configs, inventory and topology through read-only tools,
            and each answer lists its sources.
          </p>
        )}
        {messages.length === 0 && !status.ready && status.problem && (
          <div className="chat-notice">
            <StatusTag level="medium" label="Model not ready" />
            <Markdown text={status.problem} />
          </div>
        )}
        {messages.map((message) => (
          <ChatMessage key={message.id} message={message} resolveCitation={resolveCitation} />
        ))}
        {pending && <p className="chat-pending">using {status.model}. It can take up to a minute…</p>}
      </div>

      <div className="chat-foot">
        <details open={showSuggestions} onToggle={(e) => setShowSuggestions(e.currentTarget.open)}>
          <summary>Suggested questions</summary>
          <div className="suggestions">
            {SUGGESTIONS.map((question) => (
              <button key={question} type="button" disabled={pending} onClick={() => void ask(question)}>
                {question}
              </button>
            ))}
          </div>
        </details>
        <form className="chat-form" onSubmit={onSubmit}>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about findings, routers or failures…"
            maxLength={1000}
            aria-label="Question for the assistant"
          />
          <button type="submit" className="primary-button" disabled={pending || !input.trim()}>
            Ask
          </button>
        </form>
      </div>
    </div>
  )
}

function ChatMessage({
  message,
  resolveCitation,
}: {
  message: Message
  resolveCitation: (citation: Citation) => (() => void) | null
}) {
  if (message.role === 'user') return <div className="msg msg-user">{message.text}</div>
  if (message.role === 'error') {
    return (
      <div className="msg msg-bot">
        <StatusTag level="critical" label="Assistant unavailable" />
        <Markdown text={message.text} />
      </div>
    )
  }

  const { reply } = message
  return (
    <div className="msg msg-bot">
      <Markdown text={reply.answer} />
      {reply.unverified_refs.length > 0 ? (
        <p className="msg-note">
          Mentions {reply.unverified_refs.join(', ')}, which no tool returned. Check before relying on this answer.
        </p>
      ) : (
        !reply.grounded && <p className="msg-note">No audit data was used for this answer.</p>
      )}
      {reply.citations.length > 0 && (
        <div className="msg-meta">
          <span className="msg-meta-label">Sources</span>
          {reply.citations.map((citation, i) => {
            const show = resolveCitation(citation)
            return show ? (
              <button key={i} type="button" className="cite" title={citation.detail} onClick={show}>
                {citation.ref}
              </button>
            ) : (
              <span key={i} className="cite" title={citation.detail}>
                {citation.ref}
              </span>
            )
          })}
        </div>
      )}
      {reply.tool_traces.length > 0 && (
        <div className="msg-meta">
          <span className="msg-meta-label">Tools</span>
          {reply.tool_traces.map((trace, i) => (
            <code key={i} title={trace.summary}>
              {callLabel(trace)}
            </code>
          ))}
        </div>
      )}
    </div>
  )
}

/** A tool call as the model made it, e.g. read_config("P4", "ntp"). */
function callLabel(trace: ToolTrace): string {
  const args = Object.values(trace.arguments).filter((value) => value !== '' && value != null)
  return `${trace.tool}(${args.map((value) => JSON.stringify(value)).join(', ')})`
}
