"use client"

import { CircleAlert, CircleCheck, CircleX, Loader2, Timer } from "lucide-react"
import { motion, useReducedMotion } from "motion/react"
import { useEffect, useState } from "react"

import {
  useChat,
  type ChatMessage,
  type Decision,
} from "@/components/chat/chat-provider"
import { useI18n } from "@/components/i18n-provider"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

const STATE: Record<
  Decision | "attente",
  { head: string; border: string; icon: typeof CircleCheck | null }
> = {
  attente: {
    head: "bg-ochre/10 text-warning",
    border: "border-ochre/45",
    icon: null,
  },
  confirmee: {
    head: "bg-success/10 text-success",
    border: "border-success/35",
    icon: CircleCheck,
  },
  annulee: {
    head: "bg-muted text-muted-foreground",
    border: "border-border",
    icon: CircleX,
  },
  expiree: {
    head: "bg-destructive/8 text-destructive",
    border: "border-destructive/30",
    icon: CircleAlert,
  },
}

function secondsLeft(expiresAt: string): number {
  return Math.max(0, Math.round((Date.parse(expiresAt) - Date.now()) / 1000))
}

/**
 * SA-63 — the write the agent prepared, shown before anything is saved. Only the candidate's
 * click saves it, once; the server refuses it after the deadline.
 */
export function ConfirmationCard({
  message,
  index,
}: {
  message: ChatMessage
  index: number
}) {
  const { decide } = useChat()
  const { t: all } = useI18n()
  const t = all.chat.confirmation
  const reduceMotion = useReducedMotion()
  const action = message.confirmation
  const [left, setLeft] = useState(() =>
    action ? secondsLeft(action.expire_le) : 0
  )
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<"forbidden" | "failed" | null>(null)

  const waiting = !message.decision
  useEffect(() => {
    if (!action || !waiting) return
    const timer = window.setInterval(
      () => setLeft(secondsLeft(action.expire_le)),
      1000
    )
    return () => window.clearInterval(timer)
  }, [action, waiting])

  if (!action) return null
  // The card appears when the answer arrives (message.at): the bar starts full.
  const expiresAt = Date.parse(action.expire_le)
  const total = Math.max(
    1,
    Math.round((expiresAt - (message.at ?? expiresAt - 300_000)) / 1000)
  )
  const state: Decision | "attente" =
    message.decision ?? (left === 0 ? "expiree" : "attente")
  const { head, border, icon: Icon } = STATE[state]
  const recap = action.recapitulatif
  const formation = recap.formation ?? ""

  const choose = async (accepted: boolean) => {
    setBusy(true)
    setProblem(null)
    const result = await decide(index, accepted, {
      confirmee: t.saved(formation),
      annulee: t.cancelledReply,
    })
    if (result === "forbidden" || result === "failed") setProblem(result)
    setBusy(false)
  }

  const title = {
    attente: t.title,
    confirmee: t.confirmed,
    annulee: t.cancelled,
    expiree: t.expired,
  }[state]
  const note = {
    attente: null,
    confirmee: t.savedNote,
    annulee: t.cancelledNote,
    expiree: t.expiredNote,
  }[state]

  return (
    <motion.section
      aria-label={title}
      initial={reduceMotion ? false : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      className={cn(
        "mt-3 overflow-hidden rounded-2xl border bg-card text-start shadow-[0_18px_40px_-28px_rgb(10_35_66/60%)]",
        border
      )}
    >
      <div
        className={cn(
          "flex flex-wrap items-center justify-between gap-2 border-b border-border/70 px-4 py-3",
          head
        )}
      >
        <p className="flex items-center gap-2 text-sm font-semibold">
          {Icon ? <Icon className="size-4" aria-hidden="true" /> : null}
          {title}
        </p>
        {state === "attente" ? (
          <p
            role="timer"
            aria-live="off"
            className="flex items-center gap-1.5 text-xs font-semibold text-warning"
          >
            <Timer className="size-3.5" aria-hidden="true" />
            {t.remaining(
              Math.floor(left / 60),
              String(left % 60).padStart(2, "0")
            )}
          </p>
        ) : null}
      </div>
      <dl className="grid grid-cols-[minmax(0,9rem)_1fr] gap-x-3 gap-y-2 px-4 py-3 text-sm">
        <dt className="text-muted-foreground">{t.action}</dt>
        <dd className="font-semibold">
          {t.actions[recap.action ?? "enregistrer"] ?? t.actions.enregistrer}
        </dd>
        <dt className="text-muted-foreground">{t.formation}</dt>
        <dd className="font-semibold" dir="auto">
          {formation}
        </dd>
        {recap.code ? (
          <>
            <dt className="text-muted-foreground">{t.code}</dt>
            <dd dir="ltr" className="text-start">
              {recap.code}
            </dd>
          </>
        ) : null}
        {recap.etablissement ? (
          <>
            <dt className="text-muted-foreground">{t.institution}</dt>
            <dd>{recap.etablissement}</dd>
          </>
        ) : null}
      </dl>
      {state === "attente" ? (
        <div className="px-4 pb-4">
          <div
            aria-hidden="true"
            className="mb-3 h-1 overflow-hidden rounded-full bg-muted"
          >
            <div
              className="h-full rounded-full bg-ochre transition-[width] duration-1000 ease-linear"
              style={{ width: `${Math.min(100, (left / total) * 100)}%` }}
            />
          </div>
          <p className="mb-3 text-xs leading-5 text-muted-foreground">
            {t.notice}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              className="min-h-11 rounded-xl px-5"
              disabled={busy}
              onClick={() => void choose(true)}
            >
              {busy ? (
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              ) : null}
              {busy ? t.pending : t.confirm}
            </Button>
            <Button
              type="button"
              variant="outline"
              className="min-h-11 rounded-xl px-5"
              disabled={busy}
              onClick={() => void choose(false)}
            >
              {t.cancel}
            </Button>
          </div>
          {problem ? (
            <p role="alert" className="mt-3 text-sm text-destructive">
              {t[problem]}
            </p>
          ) : null}
        </div>
      ) : (
        <p role="status" className="px-4 pb-4 text-xs text-muted-foreground">
          {note}
        </p>
      )}
    </motion.section>
  )
}
