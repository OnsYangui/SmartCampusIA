"use client"

import { Check } from "lucide-react"
import { motion, useReducedMotion } from "motion/react"

import { type ChatMessage, useChat } from "@/components/chat/chat-provider"
import { useI18n } from "@/components/i18n-provider"
import { cn } from "@/lib/utils"

// SA-76 — the agent writes what it noted and the free slots in its message too; the chat shows
// them as a progress bar and as buttons, so these paragraphs are not repeated as text.
const PROCEDURE_HEADINGS = ["Préinscription —", "Rendez-vous d’entretien —"]

/** The message without the paragraphs that the progress or the slot buttons already show. */
export function visibleText(message: ChatMessage): string {
  if (!message.procedure && !message.confirmation) return message.content
  return message.content
    .split("\n\n")
    .filter(
      (paragraph) =>
        !PROCEDURE_HEADINGS.some((heading) => paragraph.startsWith(heading))
    )
    .join("\n\n")
}

/** Pre-registration progress, or the free interview slots grouped by day. */
export function ProcedureView({
  message,
  latest,
}: {
  message: ChatMessage
  latest: boolean
}) {
  const { send, pending } = useChat()
  const { t: all } = useI18n()
  const t = all.chat.procedure
  const reduceMotion = useReducedMotion()
  const procedure = message.procedure
  if (!procedure) return null

  if (procedure.kind === "preregistration") {
    if (message.confirmation) return null // the summary card shows everything
    const total = procedure.done.length + procedure.missing.length
    const share = total ? Math.round((procedure.done.length / total) * 100) : 0
    return (
      <div className="mt-3 grid gap-2.5 rounded-xl border border-border bg-muted/40 p-3.5 text-start">
        <div className="flex items-center justify-between gap-3">
          <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            {t.progressTitle}
          </span>
          <span className="text-sm font-semibold text-primary tabular-nums">
            {procedure.done.length} / {total}
          </span>
        </div>
        <div
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={total}
          aria-valuenow={procedure.done.length}
          aria-label={t.progressLabel}
          className="h-1.5 overflow-hidden rounded-full bg-border/70"
        >
          <motion.div
            className="h-full rounded-full bg-primary"
            initial={reduceMotion ? false : { width: 0 }}
            animate={{ width: `${share}%` }}
            transition={{ duration: 0.7, ease: "easeOut" }}
          />
        </div>
        <ul className="flex flex-wrap gap-1.5">
          {procedure.done.map((label) => (
            <li
              key={label}
              className="flex items-center gap-1 rounded-full bg-primary/8 px-2.5 py-1 text-xs font-medium text-primary"
            >
              <Check className="size-3" aria-hidden="true" />
              {label}
            </li>
          ))}
          {procedure.missing.map((label, index) => (
            <li
              key={label}
              className={cn(
                "rounded-full px-2.5 py-1 text-xs",
                index === 0
                  ? "border border-dashed border-ochre/60 bg-ochre/10 font-semibold text-ochre-strong"
                  : "bg-card text-muted-foreground"
              )}
            >
              {label}
            </li>
          ))}
        </ul>
      </div>
    )
  }

  if (!procedure.slots.length) return null
  const days = procedure.slots.reduce<Record<string, typeof procedure.slots>>(
    (groups, slot) => ({
      ...groups,
      [slot.day]: [...(groups[slot.day] ?? []), slot],
    }),
    {}
  )
  return (
    <div className="mt-3 grid gap-3 text-start">
      {Object.entries(days).map(([day, slots]) => (
        <div key={day} className="grid gap-2">
          <span className="text-sm font-semibold">{day}</span>
          <div className="flex flex-wrap gap-2">
            {slots.map((slot) => (
              <button
                key={slot.number}
                type="button"
                disabled={!latest || pending}
                onClick={() => void send(String(slot.number))}
                aria-label={t.slotLabel(slot.number, day, slot.start, slot.end)}
                className="flex min-h-12 min-w-26 flex-col items-start justify-center rounded-xl border border-border bg-background px-3.5 py-1.5 text-sm transition-[transform,box-shadow,background-color,border-color] hover:-translate-y-px hover:border-primary/50 hover:shadow-[0_8px_18px_-10px_rgb(10_35_66/45%)] focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none disabled:pointer-events-none disabled:opacity-60"
              >
                <span className="font-semibold tabular-nums">
                  {slot.start} – {slot.end}
                </span>
                {slot.location && (
                  <span className="text-xs text-muted-foreground">
                    {slot.location}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      ))}
      {latest && (
        <span className="text-xs text-muted-foreground">{t.slotsHint}</span>
      )}
    </div>
  )
}
