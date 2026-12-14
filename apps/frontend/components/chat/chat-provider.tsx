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
/** SA-76 — a free interview slot; clicking it sends its number. */
export type SlotOption = {
  number: number
  starts_at: string
  day: string
  start: string
  end: string
  location: string | null
}
/** SA-76 — where a guided procedure stands: fields noted and missing, or slots to choose. */
export type ChatProcedure = {
  kind: "preregistration" | "interview"
  done: string[]
  missing: string[]
  slots: SlotOption[]
}
/** SA-76 — an action the agent prepared (pre-registration, interview), waiting for a click. */
export type ChatConfirmation = {
  id: string
  tool: string
  action: string
  summary: { label: string; value: string; group?: string | null }[]
  subtitle?: string | null
  slot?: SlotOption | null
  /** Sent back unchanged: the Backend checks they are the ones of the summary. */
  arguments: Record<string, unknown>
  expires_at: string
}
export type ChatMessage = {
  role: "user" | "assistant"
  content: string
  sources?: ChatSource[]
  /** `no_evidence`, `clarification`, `smalltalk` or `answered`, as the API says. */
  status?: string
  /** Time the message was added, in milliseconds. */
  at?: number
  confirmation?: ChatConfirmation
  procedure?: ChatProcedure
  /** What became of the confirmation: confirmed, cancelled or no longer valid. */
  resolution?: "confirmed" | "cancelled" | "expired"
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
  /** Answers the confirmation of message `index`; false when the request failed. */
  answerConfirmation: (index: number, accepted: boolean) => Promise<boolean>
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
              confirmation?: ChatConfirmation
              procedure?: ChatProcedure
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
              confirmation: result.confirmation ?? undefined,
              procedure: result.procedure ?? undefined,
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

  const resolve = useCallback(
    (index: number, resolution: ChatMessage["resolution"]) => {
      setMessages((current) => {
        const next = current.map((message, position) =>
          position === index ? { ...message, resolution } : message
        )
        window.sessionStorage.setItem(MESSAGES_KEY, JSON.stringify(next))
        return next
      })
    },
    []
  )

  const answerConfirmation = useCallback(
    async (index: number, accepted: boolean): Promise<boolean> => {
      const confirmation = messages[index]?.confirmation
      const id =
        conversationId.current ??
        window.sessionStorage.getItem(CONVERSATION_KEY)
      if (!confirmation || !id) return false
      try {
        const response = await apiFetch(
          `/sessions/${id}/confirmations/${confirmation.id}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              tool: confirmation.tool,
              arguments: confirmation.arguments,
              accepted,
            }),
          }
        )
        // Expired (410), already used or changed (409): a new summary is needed.
        if (response.status === 410 || response.status === 409) {
          resolve(index, "expired")
          return true
        }
        if (!response.ok) return false
        const result: { message: string; status?: string } =
          await response.json()
        resolve(index, accepted ? "confirmed" : "cancelled")
        append({
          role: "assistant",
          content: result.message,
          status: result.status,
        })
        return true
      } catch {
        return false
      }
    },
    [messages, resolve, append]
  )

  const newConversation = useCallback(async () => {
    if (pending) return
    setError(null)
    setMessages([])
    window.sessionStorage.removeItem(MESSAGES_KEY)
    window.sessionStorage.removeItem(CONVERSATION_KEY)
    conversationId.current = null
  }, [pending])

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
      answerConfirmation,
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
      answerConfirmation,
    ]
  )
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>
}

export function useChat(): ChatContextValue {
  const context = useContext(ChatContext)
  if (!context) throw new Error("useChat must be used inside <ChatProvider>")
  return context
}
