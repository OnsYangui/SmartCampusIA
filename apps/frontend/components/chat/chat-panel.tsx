"use client"

import {
  RefreshCw,
  SendHorizontal,
  Sparkles,
  Square,
  UserRound,
} from "lucide-react"
import { motion, useReducedMotion } from "motion/react"
import { useEffect, useRef } from "react"

import { useChat } from "@/components/chat/chat-provider"
import { ProfileReply } from "@/components/chat/profile-reply"
import { AccountPrompt } from "@/components/chat/account-prompt"
import { ConfirmationCard } from "@/components/chat/confirmation-card"
import { ProcedureView, visibleText } from "@/components/chat/procedure-view"
import { useI18n } from "@/components/i18n-provider"
import { Button } from "@/components/ui/button"
import { splitCitations } from "@/lib/citations"
import { cn } from "@/lib/utils"

export function ChatPanel({
  className,
  autoFocus = false,
}: {
  className?: string
  autoFocus?: boolean
}) {
  const { messages, pending, live, error, send, stop, retry, draft, setDraft } =
    useChat()
  const { locale, t } = useI18n()
  const endRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const reduceMotion = useReducedMotion()

  useEffect(() => {
    endRef.current?.scrollIntoView({
      block: "end",
      behavior: reduceMotion ? "auto" : "smooth",
    })
  }, [messages, pending, live.text, error, reduceMotion])

  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = "auto"
    textarea.style.height = `${Math.min(textarea.scrollHeight, 152)}px`
  }, [draft])

  const lastMessage = messages[messages.length - 1]
  useEffect(() => {
    if (lastMessage?.status === "clarification" && !pending) {
      textareaRef.current?.focus()
    }
  }, [lastMessage, pending])

  const submit = (text: string) => {
    if (!text.trim() || pending) return
    setDraft("")
    void send(text)
  }

  return (
    <div
      className={cn(
        "flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden",
        className
      )}
    >
      <div
        role="log"
        aria-label={t.chat.log}
        aria-live="polite"
        className="chat-scroll min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain px-4 py-6 sm:px-10 sm:py-8"
      >
        <div className="mx-auto flex min-h-full w-full max-w-5xl flex-col gap-5">
          <motion.div
            initial={reduceMotion ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22 }}
            className="flex max-w-[92%] gap-3 sm:max-w-[43rem]"
          >
            <span className="mt-1 grid size-10 shrink-0 place-items-center rounded-full bg-deep text-ochre shadow-sm">
              <Sparkles className="size-5" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <div className="rounded-2xl rounded-ss-sm border border-primary/15 bg-card px-5 py-4 text-[15px] leading-6 shadow-sm">
                {t.chat.greeting}
              </div>
              <p className="mt-1.5 px-2 text-xs text-muted-foreground">
                {t.chat.now}
              </p>
            </div>
          </motion.div>

          {messages.length === 0 && (
            <section className="m-auto w-full max-w-xl px-4 py-8 text-center sm:py-12">
              <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-ochre/15 text-ochre">
                <Sparkles className="size-7" aria-hidden="true" />
              </span>
              <h2 className="mt-4 font-heading text-xl font-semibold">
                {t.chat.emptyTitle}
              </h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                {t.chat.emptyText}
              </p>
            </section>
          )}

          {messages.map((message, index) => (
            <motion.div
              key={`${message.role}-${index}`}
              dir="auto"
              initial={reduceMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2 }}
              className={cn(
                "flex max-w-[95%] gap-3 sm:max-w-[43rem]",
                message.role === "user" && "flex-row-reverse self-end text-end"
              )}
            >
              <span
                className={cn(
                  "mt-1 grid size-9 shrink-0 place-items-center rounded-full",
                  message.role === "user"
                    ? "bg-muted text-primary"
                    : "bg-deep text-ochre"
                )}
              >
                {message.role === "user" ? (
                  <UserRound className="size-4" aria-hidden="true" />
                ) : (
                  <Sparkles className="size-4" aria-hidden="true" />
                )}
              </span>
              <div className="min-w-0">
                <div
                  className={cn(
                    // Each line takes its own direction: Arabic sentences and French names.
                    "overflow-wrap-anywhere rounded-2xl px-5 py-3.5 text-[15px] leading-6 whitespace-pre-wrap [unicode-bidi:plaintext]",
                    message.role === "user"
                      ? "rounded-se-sm bg-primary text-primary-foreground shadow-[0_10px_24px_-16px_rgb(13_58_110/90%)]"
                      : "rounded-ss-sm border border-primary/15 bg-card shadow-sm"
                  )}
                >
                  <span className="sr-only">
                    {message.role === "user" ? t.chat.you : t.chat.assistant}
                  </span>
                  {splitCitations(
                    visibleText(message),
                    message.sources?.flatMap((source) =>
                      source.href && source.number ? [source.number] : []
                    ) ?? []
                  ).map((segment, position) =>
                    "text" in segment ? (
                      segment.text
                    ) : (
                      <a
                        key={position}
                        href={
                          message.sources?.find(
                            (source) => source.number === segment.citation
                          )?.href ?? undefined
                        }
                        target="_blank"
                        rel="noreferrer"
                        aria-label={`${t.chat.source} ${segment.citation}`}
                        className="font-semibold text-primary underline underline-offset-2 focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none"
                      >
                        [{segment.citation}]
                      </a>
                    )
                  )}
                </div>
                {message.status === "clarification" ? (
                  <p className="mt-2 w-fit rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
                    {t.chat.clarification}
                  </p>
                ) : null}
                {message.status === "no_evidence" ? (
                  <p className="mt-2 w-fit rounded-full border border-warning/40 bg-warning/10 px-3 py-1 text-xs font-medium text-warning">
                    {t.chat.noSource}
                  </p>
                ) : null}
                {message.sources?.length ? (
                  <ul
                    aria-label={t.chat.sources}
                    className="mt-2 grid gap-2 text-start"
                  >
                    {message.sources.map((source) => (
                      <li key={source.number ?? source.label}>
                        {source.href ? (
                          <a
                            href={source.href}
                            target="_blank"
                            rel="noreferrer"
                            className="block rounded-xl border border-border bg-background px-3 py-2 text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none"
                          >
                            {source.number ? `[${source.number}] ` : null}
                            {source.label}
                          </a>
                        ) : (
                          <span className="block rounded-xl border border-border bg-background px-3 py-2 text-sm font-medium text-muted-foreground">
                            {source.number ? `[${source.number}] ` : null}
                            {source.label}
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : null}
                <ProcedureView
                  message={message}
                  latest={index === messages.length - 1}
                />
                {message.confirmation ? (
                  <ConfirmationCard message={message} index={index} />
                ) : null}
                <p
                  className={cn(
                    "mt-1.5 text-xs text-muted-foreground",
                    message.role === "user" && "text-end"
                  )}
                >
                  {message.at
                    ? new Date(message.at).toLocaleTimeString(locale, {
                        hour: "2-digit",
                        minute: "2-digit",
                      })
                    : null}
                </p>
              </div>
            </motion.div>
          ))}

          {pending && (
            <div className="flex items-center gap-3">
              <span className="grid size-10 place-items-center rounded-full bg-deep text-ochre">
                <Sparkles className="size-5" aria-hidden="true" />
              </span>
              {live.text ? (
                // Verified sentences, still provisional: the final answer replaces them.
                <div
                  data-testid="live-answer"
                  className="min-w-0 rounded-2xl rounded-ss-sm border border-dashed border-border bg-card px-5 py-4"
                >
                  <p dir="auto" className="break-words whitespace-pre-wrap">
                    {live.text}
                  </p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    {t.chat.verifying}
                  </p>
                </div>
              ) : (
                <div className="flex items-center gap-1.5 rounded-2xl rounded-ss-sm border border-border bg-card px-5 py-4">
                  <span className="sr-only">{t.chat.typing}</span>
                  {[0, 1, 2].map((dot) => (
                    <motion.span
                      key={dot}
                      aria-hidden="true"
                      className="size-2 rounded-full bg-primary/65"
                      animate={reduceMotion ? {} : { opacity: [0.25, 1, 0.25] }}
                      transition={{
                        duration: 0.9,
                        repeat: Infinity,
                        delay: dot * 0.14,
                      }}
                    />
                  ))}
                  {(live.stage === "searching" ||
                    live.stage === "queued" ||
                    live.stage === "writing") && (
                    <span
                      role="status"
                      className="ms-2 text-xs text-muted-foreground"
                    >
                      {t.chat[live.stage]}
                    </span>
                  )}
                </div>
              )}
            </div>
          )}
          {error && (
            <div
              role="alert"
              className="max-w-xl rounded-2xl border border-destructive/40 bg-destructive/8 px-4 py-3 text-sm"
            >
              <p>{t.chat.errors[error]}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void retry()}
                className="mt-2 gap-2"
              >
                <RefreshCw className="size-4" aria-hidden="true" />
                {t.chat.retry}
              </Button>
            </div>
          )}
          {!pending && <ProfileReply />}
          {!pending && <AccountPrompt />}
          <div ref={endRef} />
        </div>
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit(draft)
        }}
        className="shrink-0 border-t border-border/80 bg-background/95 px-3 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur sm:px-7 sm:py-4"
      >
        <label className="sr-only" htmlFor="chat-message">
          {t.chat.input}
        </label>
        <div className="mx-auto flex w-full max-w-5xl min-w-0 items-end gap-2 rounded-[1.45rem] border border-primary/25 bg-card p-2 shadow-[0_14px_34px_-24px_rgb(10_35_66/70%)] transition-[border-color,box-shadow] focus-within:border-primary/55 focus-within:shadow-[0_14px_34px_-20px_rgb(10_35_66/45%)]">
          <textarea
            ref={textareaRef}
            id="chat-message"
            value={draft}
            autoFocus={autoFocus}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault()
                event.currentTarget.form?.requestSubmit()
              }
            }}
            maxLength={2000}
            rows={1}
            placeholder={t.chat.placeholder}
            dir="auto"
            className="block min-h-11 min-w-0 flex-1 resize-none overflow-y-auto bg-transparent px-3 py-2.5 text-base leading-6 outline-none placeholder:text-muted-foreground"
          />
          {pending ? (
            <Button
              type="button"
              size="icon-lg"
              variant="outline"
              className="size-11 shrink-0 rounded-2xl"
              onClick={stop}
              aria-label={t.chat.stop}
              title={t.chat.stop}
            >
              <Square className="size-4 fill-current" aria-hidden="true" />
            </Button>
          ) : (
            <Button
              type="submit"
              size="icon-lg"
              className="size-11 shrink-0 rounded-2xl"
              disabled={!draft.trim()}
              aria-label={t.chat.send}
            >
              <SendHorizontal
                className="size-5 rtl:rotate-180"
                aria-hidden="true"
              />
            </Button>
          )}
        </div>
        <p className="mx-auto mt-2 w-full max-w-5xl px-3 text-xs text-muted-foreground">
          {t.chat.keyboardHint}
        </p>
      </form>
    </div>
  )
}
