"use client"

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
export type ChatSource = { label: string; href?: string | null }
export type ChatMessage = {
  role: "user" | "assistant"
  content: string
  sources?: ChatSource[]
}
/** Translated by the views (messages.chat.errors), so a language switch also applies to errors. */
export type ChatError = "rate" | "timeout" | "unavailable" | "session"

type ChatContextValue = {
  messages: ChatMessage[]
  pending: boolean
  error: ChatError | null
  send: (message: string) => Promise<void>
  /** Text in the message box, shared by the widget and /chat. */
  draft: string
  setDraft: (draft: string) => void
  widgetOpen: boolean
  setWidgetOpen: (open: boolean) => void
  /** Opens the floating assistant with a prefilled message the visitor can edit before sending. */
  openWithDraft: (draft: string) => void
  newConversation: () => Promise<void>
  retry: () => Promise<void>
}

const CONVERSATION_KEY = "smartcampus.conversation_id"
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
      const next = [...current, message]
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
        const response = await fetch("/api/v1/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ conversation_id: id, message }),
        })
        if (!response.ok)
          throw new ChatFailure(ERRORS[response.status] ?? "unavailable")
        const result: { message: string; sources?: ChatSource[] } =
          await response.json()
        // Sources are opt-in: the current API does not return them, but this keeps
        // provenance visible when the RAG response contract adds official citations.
        append({
          role: "assistant",
          content: result.message,
          sources: Array.isArray(result.sources) ? result.sources : undefined,
        })
      } catch (cause) {
        // fetch() rejects with a TypeError when the network is down.
        lastFailedMessage.current = message
        setError(cause instanceof ChatFailure ? cause.kind : "unavailable")
      } finally {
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

  const retry = useCallback(async () => {
    if (lastFailedMessage.current) await send(lastFailedMessage.current)
  }, [send])

  const value = useMemo(
    () => ({
      messages,
      pending,
      error,
      send,
      draft,
      setDraft,
      widgetOpen,
      setWidgetOpen,
      openWithDraft,
      newConversation,
      retry,
    }),
    [
      messages,
      pending,
      error,
      send,
      draft,
      widgetOpen,
      openWithDraft,
      newConversation,
      retry,
    ]
  )
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>
}

export function useChat(): ChatContextValue {
  const context = useContext(ChatContext)
  if (!context) throw new Error("useChat must be used inside <ChatProvider>")
  return context
}
