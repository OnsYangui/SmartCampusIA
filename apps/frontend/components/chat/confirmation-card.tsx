"use client"

import {
  CalendarDays,
  Check,
  ClipboardCheck,
  Clock3,
  Loader2,
  PencilLine,
  SendHorizontal,
  ShieldCheck,
} from "lucide-react"
import { motion, useReducedMotion } from "motion/react"
import { useEffect, useState } from "react"

import { type ChatMessage, useChat } from "@/components/chat/chat-provider"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

// SA-76 — the agent's procedures are guided in French, like the summary it writes.
const TEXT = {
  consent:
    "Rien n'est enregistré avant ton clic. En confirmant, tu acceptes le traitement de tes données pour ta candidature.",
  edit: "Modifier",
  cancel: "Annuler",
  otherSlot: "Choisir un autre créneau",
  failed: "L'envoi n'a pas abouti. Réessaie dans un instant.",
  expired:
    "Cette confirmation n'est plus valable. Réécris ta demande pour afficher un nouveau récapitulatif.",
  cancelled: "Annulé : rien n'a été enregistré.",
}
const NEXT_STEPS = [
  "Préinscrit",
  "Étude du dossier",
  "Orientation",
  "Entretien",
]
const MONTHS = [
  "Janv.",
  "Févr.",
  "Mars",
  "Avr.",
  "Mai",
  "Juin",
  "Juil.",
  "Août",
  "Sept.",
  "Oct.",
  "Nov.",
  "Déc.",
]

/** Seconds left before the confirmation expires, updated every second. */
function useSecondsLeft(expiresAt: string | undefined, running: boolean) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running])
  if (!expiresAt) return 0
  return Math.max(0, Math.floor((new Date(expiresAt).getTime() - now) / 1000))
}

/** The summary of an action the agent prepared, confirmed or cancelled by one click. */
export function ConfirmationCard({
  message,
  index,
}: {
  message: ChatMessage
  index: number
}) {
  const { answerConfirmation, pending, setDraft } = useChat()
  const reduceMotion = useReducedMotion()
  const [busy, setBusy] = useState<"accept" | "refuse" | null>(null)
  const [failed, setFailed] = useState(false)
  const confirmation = message.confirmation
  const resolution = message.resolution
  const left = useSecondsLeft(confirmation?.expires_at, !resolution)
  if (!confirmation) return null

  const booking = confirmation.tool === "book_interview"
  const open = !resolution && left > 0
  const shownResolution = resolution ?? (left === 0 ? "expired" : undefined)
  const Icon = booking ? CalendarDays : ClipboardCheck
  const groups = confirmation.summary.reduce<
    Record<string, typeof confirmation.summary>
  >((all, line) => {
    const group = line.group ?? ""
    return { ...all, [group]: [...(all[group] ?? []), line] }
  }, {})
  const slot = confirmation.slot
  const date = slot ? new Date(slot.starts_at) : null

  async function answer(accepted: boolean) {
    setBusy(accepted ? "accept" : "refuse")
    setFailed(false)
    const ok = await answerConfirmation(index, accepted)
    setFailed(!ok)
    setBusy(null)
  }

  return (
    <motion.section
      aria-label={confirmation.action}
      initial={reduceMotion ? false : { opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      className="mt-3 overflow-hidden rounded-2xl border border-border bg-card text-start shadow-[0_18px_40px_-24px_rgb(10_35_66/55%)]"
    >
      <header className="flex items-center justify-between gap-3 bg-deep px-5 py-4 text-deep-foreground">
        <div className="flex min-w-0 items-center gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-ochre/20 text-ochre">
            <Icon className="size-5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="font-semibold">{confirmation.action}</p>
            {confirmation.subtitle && !booking && (
              <p className="truncate text-xs text-deep-foreground/70">
                {confirmation.subtitle}
              </p>
            )}
          </div>
        </div>
        {open ? (
          <span
            className="flex shrink-0 items-center gap-1.5 rounded-full border border-ochre/45 bg-ochre/15 px-2.5 py-1 text-xs font-semibold text-ochre tabular-nums"
            aria-label={`Valable encore ${Math.ceil(left / 60)} minutes`}
          >
            <Clock3 className="size-3.5" aria-hidden="true" />
            {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
          </span>
        ) : shownResolution === "confirmed" ? (
          <span className="shrink-0 rounded-full bg-emerald-400 px-2.5 py-1 text-xs font-semibold text-deep">
            {booking ? "Réservé" : "Envoyée"}
          </span>
        ) : null}
      </header>

      {booking && slot && date ? (
        <div className="flex items-center gap-4 border-b border-muted px-5 py-4">
          <div className="w-19 shrink-0 overflow-hidden rounded-xl border border-border text-center">
            <div className="bg-ochre py-1 text-xs font-semibold tracking-wide text-deep uppercase">
              {MONTHS[date.getMonth()]}
            </div>
            <div className="font-heading text-3xl font-semibold">
              {slot.day.split(" ")[1]}
            </div>
            <div className="pb-1.5 text-xs text-muted-foreground">
              {slot.day.split(" ")[0]}
            </div>
          </div>
          <div className="grid gap-1 text-sm">
            <strong className="text-lg tabular-nums">
              {slot.start} – {slot.end}
            </strong>
            {slot.location && (
              <span className="text-muted-foreground">{slot.location}</span>
            )}
            {confirmation.subtitle && (
              <span className="text-muted-foreground">
                {confirmation.subtitle}
              </span>
            )}
          </div>
        </div>
      ) : (
        <div className="grid gap-x-6 px-5 sm:grid-cols-2">
          {Object.entries(groups).map(([group, lines]) => (
            <div
              key={group}
              className="grid gap-2 border-b border-muted py-3.5"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold tracking-wider text-ochre-strong uppercase">
                  {group}
                </span>
                {open && (
                  <button
                    type="button"
                    onClick={() => setDraft(`${lines[0].label} : `)}
                    aria-label={`${TEXT.edit} ${group}`}
                    className="flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-primary transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none"
                  >
                    <PencilLine className="size-3.5" aria-hidden="true" />
                    {TEXT.edit}
                  </button>
                )}
              </div>
              <dl className="grid gap-1.5 text-sm">
                {lines.map((line) => (
                  <div key={line.label} className="flex justify-between gap-3">
                    <dt className="text-muted-foreground">{line.label}</dt>
                    <dd className="text-end font-medium break-words">
                      {line.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
      )}

      {open ? (
        <div className="grid gap-3.5 px-5 pt-3.5 pb-5">
          {!booking && (
            <p className="flex gap-2 text-xs leading-5 text-muted-foreground">
              <ShieldCheck
                className="mt-0.5 size-4 shrink-0 text-primary"
                aria-hidden="true"
              />
              {TEXT.consent}
            </p>
          )}
          <div className="flex flex-wrap gap-2.5">
            <Button
              type="button"
              onClick={() => void answer(true)}
              disabled={busy !== null || pending}
              className="min-h-11 gap-2 px-5 transition-[transform,box-shadow] hover:-translate-y-px hover:shadow-[0_8px_18px_-10px_rgb(10_35_66/60%)]"
            >
              {busy === "accept" ? (
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              ) : booking ? (
                <Check className="size-4" aria-hidden="true" />
              ) : (
                <SendHorizontal className="size-4" aria-hidden="true" />
              )}
              {busy === "accept"
                ? booking
                  ? "Réservation…"
                  : "Envoi en cours…"
                : booking
                  ? "Confirmer ce créneau"
                  : "Confirmer et envoyer"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => void answer(false)}
              disabled={busy !== null || pending}
              className="min-h-11 px-5"
            >
              {booking ? TEXT.otherSlot : TEXT.cancel}
            </Button>
          </div>
          {failed && (
            <p role="alert" className="text-xs text-destructive">
              {TEXT.failed}
            </p>
          )}
        </div>
      ) : shownResolution === "confirmed" ? (
        <div className="grid gap-4 px-5 py-4">
          <div className="flex items-center gap-3">
            <motion.span
              initial={reduceMotion ? false : { scale: 0.6, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ type: "spring", stiffness: 380, damping: 18 }}
              className="grid size-10 place-items-center rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300"
            >
              <Check className="size-5" strokeWidth={2.6} aria-hidden="true" />
            </motion.span>
            <div>
              <p className="font-semibold">
                {booking ? "Entretien confirmé" : "Préinscription envoyée"}
              </p>
              <p className="text-sm text-muted-foreground">
                {booking
                  ? "Le créneau est bloqué pour toi. Statut : entretien planifié."
                  : "Statut : préinscrit."}
              </p>
            </div>
          </div>
          {!booking && (
            <ol
              aria-label="Suite de ta candidature"
              className="grid grid-cols-4 gap-2"
            >
              {NEXT_STEPS.map((step, position) => (
                <li key={step} className="grid gap-1.5">
                  <span
                    className={cn(
                      "h-1.5 rounded-full",
                      position === 0 ? "bg-emerald-600" : "bg-muted"
                    )}
                  />
                  <span
                    className={cn(
                      "text-xs",
                      position === 0
                        ? "font-semibold text-emerald-700 dark:text-emerald-300"
                        : "text-muted-foreground"
                    )}
                  >
                    {step}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </div>
      ) : (
        <p
          role="status"
          className={cn(
            "px-5 py-4 text-sm",
            shownResolution === "expired"
              ? "text-ochre-strong"
              : "text-muted-foreground"
          )}
        >
          {shownResolution === "expired" ? TEXT.expired : TEXT.cancelled}
        </p>
      )}
    </motion.section>
  )
}
