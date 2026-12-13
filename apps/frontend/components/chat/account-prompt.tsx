"use client"

import { CircleAlert, CircleCheck, Loader2, UserRoundPlus } from "lucide-react"
import Link from "next/link"
import { useEffect, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { CONVERSATION_KEY, useChat } from "@/components/chat/chat-provider"
import { useI18n } from "@/components/i18n-provider"
import { Button } from "@/components/ui/button"
import { ApiError, linkConversation } from "@/lib/auth"
import { cn } from "@/lib/utils"

// Id of the conversation already tied to the account, kept for the tab like the transcript.
const LINKED_KEY = "smartcampus.linked_conversation"
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const FIELD =
  "h-11 w-full rounded-xl border border-input bg-background px-3 text-[15px] outline-none transition-[border-color,box-shadow] placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:ring-4 focus-visible:ring-ring/15 disabled:opacity-70"

type Mode = "register" | "login"

/**
 * SA-84 — progressive sign-in. The visitor chats without an account; once the assistant has
 * answered, they may sign in or create an account and, with their consent, tie the temporary
 * conversation to their profile. The same conversation then goes on.
 */
export function AccountPrompt() {
  const { user, loading, signIn, signUp, signOut } = useAuth()
  const { messages } = useChat()
  const { t: all } = useI18n()
  const t = all.chat.account

  const [open, setOpen] = useState(false)
  const [mode, setMode] = useState<Mode>("register")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [linked, setLinked] = useState(false)

  // Re-read when the transcript changes: a new conversation has a new id, so it is not linked.
  useEffect(() => {
    const id = window.sessionStorage.getItem(CONVERSATION_KEY)
    // eslint-disable-next-line react-hooks/set-state-in-effect -- sessionStorage only exists after hydration
    setLinked(!!id && window.sessionStorage.getItem(LINKED_KEY) === id)
  }, [messages])

  const answered = messages.some((message) => message.role === "assistant")
  if (loading || !answered) return null
  // Staff accounts have no candidate profile to link a conversation to.
  if (user && user.role !== "candidate") return null

  if (linked) {
    return (
      <p
        role="status"
        className="flex w-fit max-w-xl items-center gap-2 rounded-2xl border border-primary/20 bg-primary/5 px-4 py-2.5 text-sm"
      >
        <CircleCheck
          className="size-4 shrink-0 text-primary"
          aria-hidden="true"
        />
        {t.linked}
      </p>
    )
  }

  const explain = (cause: unknown, signing: Mode | null): string => {
    const status = cause instanceof ApiError ? cause.status : 0
    if (status === 409) return t.errors.exists
    if (status === 422 && signing) return t.errors.fields
    if (status === 401 && signing === "login") return t.errors.invalid
    if (status === 401 || status === 404) return t.errors.expired
    if (status === 429) return t.errors.rate
    if (status === 0 || status >= 500) return t.errors.server
    return signing ? t.errors.invalid : t.errors.link
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    if (!user) {
      const validEmail = EMAIL.test(email.trim())
      const validPassword =
        mode === "register" ? password.length >= 8 : !!password
      if (!validEmail || !validPassword) {
        setError(t.errors.fields)
        return
      }
    }
    if (!consent) {
      setError(t.errors.consent)
      return
    }
    setError(null)
    setBusy(true)
    let step: Mode | null = null
    try {
      if (!user) {
        step = mode
        const account =
          mode === "register"
            ? await signUp(email.trim(), password)
            : await signIn(email.trim(), password)
        if (account.role !== "candidate") {
          await signOut()
          setError(t.errors.notCandidate)
          return
        }
        step = null
      }
      const id = window.sessionStorage.getItem(CONVERSATION_KEY)
      if (!id) {
        setError(t.errors.expired)
        return
      }
      await linkConversation(id)
      window.sessionStorage.setItem(LINKED_KEY, id)
      setPassword("")
      setLinked(true)
    } catch (cause) {
      setError(explain(cause, step))
    } finally {
      setBusy(false)
    }
  }

  const shell =
    "max-w-xl rounded-2xl border border-primary/20 bg-card px-5 py-4 text-sm shadow-sm"

  const consentField = (
    <label className="flex cursor-pointer items-start gap-2.5 text-sm leading-5">
      <input
        type="checkbox"
        checked={consent}
        onChange={(event) => setConsent(event.target.checked)}
        disabled={busy}
        className="mt-0.5 size-4 shrink-0 accent-[var(--primary)]"
      />
      <span>
        {t.consent}{" "}
        <Link
          href="/confidentialite"
          target="_blank"
          className="text-primary underline underline-offset-2"
        >
          {t.privacy}
        </Link>
      </span>
    </label>
  )

  const errorLine = error ? (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/8 px-3 py-2 text-sm"
    >
      <CircleAlert
        className="mt-0.5 size-4 shrink-0 text-destructive"
        aria-hidden="true"
      />
      {error}
    </p>
  ) : null

  // Already signed in as a candidate: only the consent is missing.
  if (user) {
    return (
      <form
        onSubmit={submit}
        className={cn(shell, "grid gap-3")}
        aria-busy={busy}
      >
        <p>{t.signedIn}</p>
        {consentField}
        {errorLine}
        <Button type="submit" disabled={busy} className="h-10 w-fit px-4">
          {busy && <Loader2 className="animate-spin" aria-hidden="true" />}
          {busy ? t.pending : t.submitLink}
        </Button>
      </form>
    )
  }

  if (!open) {
    return (
      <div className={cn(shell, "flex flex-wrap items-center gap-3")}>
        <div className="min-w-0 flex-1 basis-56">
          <p className="font-medium">{t.title}</p>
          <p className="mt-0.5 text-muted-foreground">{t.text}</p>
        </div>
        <Button
          type="button"
          variant="outline"
          onClick={() => setOpen(true)}
          className="h-10 gap-2 px-4"
        >
          <UserRoundPlus aria-hidden="true" />
          {t.open}
        </Button>
      </div>
    )
  }

  return (
    <form
      onSubmit={submit}
      className={cn(shell, "grid gap-3")}
      aria-busy={busy}
      noValidate
    >
      <p className="font-medium">{t.title}</p>
      <div role="group" className="flex gap-2">
        {(["register", "login"] as const).map((value) => (
          <Button
            key={value}
            type="button"
            size="sm"
            variant={mode === value ? "default" : "outline"}
            aria-pressed={mode === value}
            onClick={() => {
              setMode(value)
              setError(null)
            }}
          >
            {t[value]}
          </Button>
        ))}
      </div>
      <label className="grid gap-1.5 font-medium">
        {t.email}
        <input
          type="email"
          dir="ltr"
          autoComplete="username"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          disabled={busy}
          className={cn(FIELD, "font-normal rtl:text-end")}
        />
      </label>
      <label className="grid gap-1.5 font-medium">
        {t.password}
        <input
          type="password"
          autoComplete={
            mode === "register" ? "new-password" : "current-password"
          }
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          disabled={busy}
          className={cn(FIELD, "font-normal")}
        />
        {mode === "register" && (
          <span className="text-xs font-normal text-muted-foreground">
            {t.passwordHint}
          </span>
        )}
      </label>
      {consentField}
      {errorLine}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy} className="h-10 px-4">
          {busy && <Loader2 className="animate-spin" aria-hidden="true" />}
          {busy
            ? t.pending
            : mode === "register"
              ? t.submitRegister
              : t.submitLogin}
        </Button>
        <Button
          type="button"
          variant="ghost"
          disabled={busy}
          onClick={() => setOpen(false)}
          className="h-10 px-4"
        >
          {t.close}
        </Button>
      </div>
    </form>
  )
}
