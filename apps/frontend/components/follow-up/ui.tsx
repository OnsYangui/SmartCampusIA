"use client"

/** SA-97 — building blocks shared by the three views of the candidates follow-up board. */

import { ChevronLeft, ChevronRight } from "lucide-react"
import Link from "next/link"
import { useEffect, useState } from "react"

import { getJson } from "@/lib/catalog-admin"
import {
  FOLLOW_UP,
  LIVE_STATES,
  TONE_CHIP,
  stateOf,
  type Summary,
  type Tone,
} from "@/lib/follow-up"
import { cn } from "@/lib/utils"

export const FILTER =
  "h-10 rounded-xl border border-input bg-card px-3 text-sm text-foreground outline-none transition-shadow focus:border-ring focus:ring-4 focus:ring-ring/15"

/** The summary feeds the counters of the tabs and of the cards. */
export function useSummary(): Summary | null {
  const [summary, setSummary] = useState<Summary | null>(null)
  useEffect(() => {
    let cancelled = false
    getJson<Summary>(`${FOLLOW_UP}/summary`).then(
      (data) => !cancelled && setSummary(data),
      () => !cancelled && setSummary(null)
    )
    return () => {
      cancelled = true
    }
  }, [])
  return summary
}

/** Programs of the manager's institution, for the "Formation" filters. */
export function usePrograms(): { id: string; name: string }[] {
  const [programs, setPrograms] = useState<{ id: string; name: string }[]>([])
  useEffect(() => {
    let cancelled = false
    getJson<{ items: { id: string; name: string }[] }>(
      "/manage/programs?size=100"
    ).then(
      (page) => !cancelled && setPrograms(page.items),
      () => !cancelled && setPrograms([])
    )
    return () => {
      cancelled = true
    }
  }, [])
  return programs
}

const VIEWS = [
  { href: "/suivi-candidats", label: "Demandes de préinscription" },
  { href: "/suivi-candidats/profils", label: "Profils identifiés" },
  { href: "/suivi-candidats/rendez-vous", label: "Rendez-vous programmés" },
]

/** The three views, with their counters and an ochre underline on the active one. */
export function FollowUpTabs({
  active,
  summary,
}: {
  active: string
  summary: Summary | null
}) {
  const counts = summary
    ? [
        summary.submitted + summary.drafts,
        summary.profiles,
        summary.appointments,
      ]
    : [null, null, null]
  return (
    <nav
      aria-label="Vues du suivi"
      className="flex animate-in flex-wrap gap-1 border-b border-border duration-500 fill-mode-both fade-in"
    >
      {VIEWS.map((view, index) => {
        const on = view.href === active
        return (
          <Link
            key={view.href}
            href={view.href}
            aria-current={on ? "page" : undefined}
            className={cn(
              "relative inline-flex h-11 items-center gap-2 px-3 text-sm transition-colors",
              on
                ? "font-semibold text-primary dark:text-foreground"
                : "font-medium text-muted-foreground hover:text-foreground"
            )}
          >
            {view.label}
            <span
              className={cn(
                "inline-flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 text-xs font-semibold",
                on
                  ? "bg-secondary text-primary dark:text-foreground"
                  : "bg-muted"
              )}
            >
              {counts[index] ?? "…"}
            </span>
            {on && (
              <span
                aria-hidden="true"
                className="absolute inset-x-3 -bottom-px h-0.5 origin-left animate-in rounded-full bg-primary duration-500 fade-in slide-in-from-left-3 dark:bg-ochre"
              />
            )}
          </Link>
        )
      })}
    </nav>
  )
}

export function ToneChip({
  tone,
  children,
  className,
}: {
  tone: Tone
  children: React.ReactNode
  className?: string
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap",
        TONE_CHIP[tone],
        className
      )}
    >
      {children}
    </span>
  )
}

/** State of an application; the states still waiting for something pulse. */
export function StateBadge({ status }: { status: string }) {
  const state = stateOf(status)
  return (
    <ToneChip tone={state.tone}>
      <span
        className={cn(
          "size-1.5 rounded-full bg-current",
          LIVE_STATES.has(status) && "animate-pulse"
        )}
      />
      {state.label}
    </ToneChip>
  )
}

export function Avatar({
  text,
  dashed,
  className,
}: {
  text: string
  dashed?: boolean
  className?: string
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-bold",
        dashed
          ? "border border-dashed border-input text-muted-foreground"
          : "bg-secondary text-primary dark:text-foreground",
        className
      )}
    >
      {text}
    </span>
  )
}

/** Compatibility bar of a recommendation, filled when it appears. */
export function ScoreBar({
  score,
  delay = 0,
  className,
}: {
  score: number
  delay?: number
  className?: string
}) {
  return (
    <span
      className={cn(
        "block h-1.5 w-24 overflow-hidden rounded-full bg-muted",
        className
      )}
    >
      <span
        style={{
          width: `${Math.max(0, Math.min(score, 100))}%`,
          animationDelay: `${delay}ms`,
        }}
        className="block h-full origin-left animate-in rounded-full bg-primary duration-700 ease-out fill-mode-both slide-in-from-left dark:bg-ochre"
      />
    </span>
  )
}

/** "1–20 sur 42" and the previous / next buttons. */
export function Pager({
  page,
  size,
  total,
  onPage,
  noun,
}: {
  page: number
  size: number
  total: number
  onPage: (page: number) => void
  noun: string
}) {
  const first = total === 0 ? 0 : (page - 1) * size + 1
  const last = Math.min(page * size, total)
  const button =
    "inline-flex h-8 items-center gap-1 rounded-lg border border-input px-3 text-[13px] font-medium transition-colors hover:bg-muted disabled:pointer-events-none disabled:opacity-50"
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-5 py-3 text-[13px] text-muted-foreground">
      <span>
        {total === 0 ? `0 ${noun}` : `${first}–${last} sur ${total} ${noun}`}
      </span>
      <div className="flex gap-1.5">
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onPage(page - 1)}
          className={button}
        >
          <ChevronLeft className="size-3.5" aria-hidden="true" />
          Précédent
        </button>
        <button
          type="button"
          disabled={last >= total}
          onClick={() => onPage(page + 1)}
          className={button}
        >
          Suivant
          <ChevronRight className="size-3.5" aria-hidden="true" />
        </button>
      </div>
    </div>
  )
}
