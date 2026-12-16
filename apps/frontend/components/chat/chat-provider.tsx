"use client"

import { readEvents } from "@/lib/sse"
import { apiFetch } from "@/lib/auth"
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react"

/** A cited official source; `href` only when the source is a public web page. */
export type ChatSource = {
  number?: number
  label: string
  href?: string | null
}
/** SA-76 — one line of the summary: the field (translated by the card) and its value. */
export type SummaryLine = { champ: string; valeur: string }
/** SA-63 — a write the agent prepared: nothing is saved before the candidate's click. */
export type PendingAction = {
  id: string
  /** The tool that writes: `preinscrire` or `reserver_entretien` (SA-76). */
  outil: string
  /** What will be done (`soumettre`, `reserver`) and the summary to check, line by line. */
  recapitulatif: { action: string; lignes: SummaryLine[] }
  /** ISO time after which the server refuses the click. */
  expire_le: string
}
/** What became of a PendingAction: saved, cancelled, or no longer valid. */
export type Decision = "confirmee" | "annulee" | "expiree"

export type ChatMessage = {
  role: "user" | "assistant"
  content: string
  sources?: ChatSource[]
  /** `no_evidence`, `clarification`, `smalltalk` or `answered`, as the API says. */
  status?: string
  /** SA-62 — the agent's tools behind this answer, in order. */
  tools?: string[]
  confirmation?: PendingAction
  decision?: Decision
  /** Time the message was added, in milliseconds. */
  at?: number
}
/** Translated by the views (messages.chat.errors), so a language switch also applies to errors. */
export type ChatError = "rate" | "timeout" | "unavailable" | "session"

export type LiveAnswer = { stage: string; text: string }

const IDLE: LiveAnswer = { stage: "", text: "" }

type ChatContextValue = {
  messages: ChatMessage[]
  pending: boolean
  error: ChatError | null
  /** The answer being written: its progress and the sentences already verified. */
  live: LiveAnswer
  send: (message: string) => Promise<void>
  stop: () => void
  /** Text in the message box, shared by the widget and /chat. */
  draft: string
  setDraft: (draft: string) => void
  widgetOpen: boolean
  setWidgetOpen: (open: boolean) => void
  /** Opens the floating assistant with a prefilled message the visitor can edit before sending. */
  openWithDraft: (draft: string) => void
  newConversation: () => Promise<void>
  retry: () => Promise<void>
  /** SA-63 — the candidate's click on the confirmation card of message `index`. */
  decide: (
    index: number,
    accepted: boolean,
    /** Fallback replies, when the server sends none (it writes them in the visitor's language). */
    replies: Partial<Record<Decision, string>>
  ) => Promise<Decision | "forbidden" | "failed">
}

export const CONVERSATION_KEY = "smartcampus.conversation_id"
// The API keeps the history server-side but exposes no read endpoint, so the transcript shown in
// the widget and on /chat is mirrored in sessionStorage for the same conversation.
const MESSAGES_KEY = "smartcampus.messages"

const ERRORS: Record<number, ChatError> = { 429: "rate", 504: "timeout" }

class ChatFailure extends Error {
  kind: ChatError
  constructor(kind: ChatError) {
    super(kind)
    this.kind = kind
  }
}

const ChatContext = createContext<ChatContextValue | null>(null)

async function openConversation(saved: string | null): Promise<string> {
  if (saved) {
    const existing = await fetch(`/api/v1/sessions/${saved}`)
    if (existing.ok) return saved
  }
  const created = await fetch("/api/v1/sessions", { method: "POST" })
  if (!created.ok) throw new ChatFailure("session")
  const session: { id: string } = await created.json()
  return session.id
}

/** One conversation shared by the floating widget and the /chat page. */
export function ChatProvider({ children }: { children: React.ReactNode }) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ChatError | null>(null)
  const [draft, setDraft] = useState("")
  const [widgetOpen, setWidgetOpen] = useState(false)
  const lastFailedMessage = useRef<string | null>(null)
  const conversationId = useRef<string | null>(null)
  const [live, setLive] = useState<LiveAnswer>(IDLE)
  const aborter = useRef<AbortController | null>(null)
  const stop = useCallback(() => aborter.current?.abort(), [])
  const openWithDraft = useCallback((text: string) => {
    setDraft(text)
    setWidgetOpen(true)
  }, [])

  useEffect(() => {
    try {
      const saved = window.sessionStorage.getItem(MESSAGES_KEY)
      // eslint-disable-next-line react-hooks/set-state-in-effect -- sessionStorage only exists after hydration
      if (saved) setMessages(JSON.parse(saved))
    } catch {
      window.sessionStorage.removeItem(MESSAGES_KEY)
    }
  }, [])

  // Saved on each append (not in an effect) so a restore can never be overwritten by [].
  const append = useCallback((message: ChatMessage) => {
    setMessages((current) => {
      const next = [...current, { ...message, at: Date.now() }]
      window.sessionStorage.setItem(MESSAGES_KEY, JSON.stringify(next))
      return next
    })
  }, [])

  const send = useCallback(
    async (text: string) => {
      const message = text.trim()
      if (!message || pending) return
      append({ role: "user", content: message })
      setError(null)
      setPending(true)
      try {
        const saved =
          conversationId.current ??
          window.sessionStorage.getItem(CONVERSATION_KEY)
        const id = await openConversation(saved)
        if (id !== saved) {
          window.sessionStorage.setItem(CONVERSATION_KEY, id)
        }
        conversationId.current = id
        const controller = new AbortController()
        aborter.current = controller
        // apiFetch adds the CSRF header once the visitor is signed in (SA-84).
        const response = await apiFetch(`/sessions/${id}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message }),
          signal: controller.signal,
        })
        if (!response.ok || !response.body)
          throw new ChatFailure(ERRORS[response.status] ?? "unavailable")
        let answered = false
        await readEvents(response.body, (name, data) => {
          if (name === "stage") {
            setLive((current) => ({ ...current, stage: String(data.name) }))
          } else if (name === "delta") {
            setLive((current) => ({
              ...current,
              text: current.text + String(data.text),
            }))
          } else if (name === "error") {
            throw new ChatFailure(ERRORS[Number(data.status)] ?? "unavailable")
          } else if (name === "final") {
            answered = true
            const result = data as {
              message: string
              status?: string
              sources?: ChatSource[]
              tools?: string[]
              confirmation?: PendingAction | null
            }
            // The validated answer replaces whatever was shown while it was written.
            setLive(IDLE)
            append({
              role: "assistant",
              content: result.message,
              status: result.status,
              sources: Array.isArray(result.sources)
                ? result.sources
                : undefined,
              tools: result.tools?.length ? result.tools : undefined,
              confirmation: result.confirmation ?? undefined,
            })
          }
        })
        if (!answered) throw new ChatFailure("unavailable")
      } catch (cause) {
        // fetch() rejects with a TypeError when the network is down.
        lastFailedMessage.current = message
        // Stopped by the visitor: not an error, and nothing unverified stays on screen.
        if (!(cause instanceof DOMException && cause.name === "AbortError"))
          setError(cause instanceof ChatFailure ? cause.kind : "unavailable")
      } finally {
        setLive(IDLE)
        aborter.current = null
        setPending(false)
      }
    },
    [pending, append]
  )

  const newConversation = useCallback(async () => {
    if (pending) return
    setError(null)
    setMessages([])
    window.sessionStorage.removeItem(MESSAGES_KEY)
    window.sessionStorage.removeItem(CONVERSATION_KEY)
    conversationId.current = null
  }, [pending])

  const decide = useCallback(
    async (
      index: number,
      accepted: boolean,
      replies: Partial<Record<Decision, string>>
    ) => {
      const pendingAction = messages[index]?.confirmation
      const id =
        conversationId.current ??
        window.sessionStorage.getItem(CONVERSATION_KEY)
      if (!pendingAction || !id) return "failed" as const
      let response: Response
      try {
        // apiFetch: the route needs the candidate's session and its CSRF header.
        response = await apiFetch(
          `/sessions/${id}/confirmations/${pendingAction.id}`,
          {
            method: "POST",
            body: JSON.stringify({ accepted }),
          }
        )
      } catch {
        return "failed" as const
      }
      if (response.status === 403) return "forbidden" as const
      // 409 / 404: already decided, expired, or no longer allowed. Nothing was saved by this click.
      const decision: Decision | null = response.ok
        ? accepted
          ? "confirmee"
          : "annulee"
        : response.status === 409 || response.status === 404
          ? "expiree"
          : null
      if (!decision) return "failed" as const
      // SA-76 — the server's reply says what was really done (sent, kept as draft, booked…).
      let serverReply: string | undefined
      if (response.ok) {
        try {
          const body = (await response.json()) as { message?: unknown }
          if (typeof body.message === "string") serverReply = body.message
        } catch {
          serverReply = undefined
        }
      }
      setMessages((current) => {
        const next = current.map((message, position) =>
          position === index ? { ...message, decision } : message
        )
        window.sessionStorage.setItem(MESSAGES_KEY, JSON.stringify(next))
        return next
      })
      const reply = serverReply ?? replies[decision]
      if (reply)
        append({ role: "assistant", content: reply, status: "answered" })
      return decision
    },
    [messages, append]
  )

  const retry = useCallback(async () => {
    if (lastFailedMessage.current) await send(lastFailedMessage.current)
  }, [send])

  const value = useMemo(
    () => ({
      messages,
      pending,
      error,
      live,
      send,
      stop,
      draft,
      setDraft,
      widgetOpen,
      setWidgetOpen,
      openWithDraft,
      newConversation,
      retry,
      decide,
    }),
    [
      messages,
      pending,
      error,
      live,
      send,
      stop,
      draft,
      widgetOpen,
      openWithDraft,
      newConversation,
      retry,
      decide,
    ]
  )
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>
}

export function useChat(): ChatContextValue {
  const context = useContext(ChatContext)
  if (!context) throw new Error("useChat must be used inside <ChatProvider>")
  return context
}
