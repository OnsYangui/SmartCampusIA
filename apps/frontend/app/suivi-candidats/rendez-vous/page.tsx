"use client"

import { Info, Search } from "lucide-react"
import { useEffect, useState } from "react"

import { ApplicationPanel } from "@/components/follow-up/application-panel"
import {
  FILTER,
  FollowUpTabs,
  Pager,
  StateBadge,
  ToneChip,
  usePrograms,
  useSummary,
} from "@/components/follow-up/ui"
import { RequireRole } from "@/components/require-role"
import { StaffShell } from "@/components/staff-shell"
import { getJson } from "@/lib/catalog-admin"
import {
  APPOINTMENT_STATES,
  FOLLOW_UP,
  RESULTS,
  formatTime,
  fullName,
  query,
  type AppointmentRow,
  type Page,
} from "@/lib/follow-up"
import { cn } from "@/lib/utils"

const SIZE = 20
const PERIODS = [
  { value: "upcoming", label: "À venir" },
  { value: "past", label: "Passés" },
  { value: "all", label: "Tous" },
]

const DAY_TITLE = new Intl.DateTimeFormat("fr-FR", {
  weekday: "long",
  day: "numeric",
  month: "long",
})

/** Appointments grouped by day, in the order of the list. */
function byDay(rows: AppointmentRow[]): [string, AppointmentRow[]][] {
  const groups = new Map<string, AppointmentRow[]>()
  for (const row of rows) {
    const key = row.starts_at.slice(0, 10)
    groups.set(key, [...(groups.get(key) ?? []), row])
  }
  return [...groups.entries()]
}

function AppointmentsContent() {
  const summary = useSummary()
  const programs = usePrograms()
  const [page, setPage] = useState<Page<AppointmentRow> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [period, setPeriod] = useState("upcoming")
  const [status, setStatus] = useState("")
  const [program, setProgram] = useState("")
  const [search, setSearch] = useState("")
  const [term, setTerm] = useState("")
  const [number, setNumber] = useState(1)
  const [opened, setOpened] = useState<string | null>(null)

  useEffect(() => {
    const timer = setTimeout(() => setTerm(search.trim()), 300)
    return () => clearTimeout(timer)
  }, [search])

  useEffect(() => {
    let cancelled = false
    const path = `${FOLLOW_UP}/appointments${query({
      period,
      status,
      program_id: program,
      q: term,
      page: number,
      size: SIZE,
    })}`
    getJson<Page<AppointmentRow>>(path).then(
      (data) => {
        if (cancelled) return
        setPage(data)
        setError(null)
      },
      (e: Error) => !cancelled && setError(e.message)
    )
    return () => {
      cancelled = true
    }
  }, [period, status, program, term, number])

  function filter(apply: () => void) {
    apply()
    setNumber(1)
  }

  const days = byDay(page?.items ?? [])

  return (
    <StaffShell
      title="Suivi des candidats"
      description="Les profils identifiés par l'assistant, les demandes de préinscription, leur état et les rendez-vous programmés des candidats de ton établissement."
    >
      <FollowUpTabs active="/suivi-candidats/rendez-vous" summary={summary} />

      <div className="flex animate-in flex-wrap items-center gap-2.5 duration-500 fill-mode-both [animation-delay:120ms] fade-in">
        <div
          role="radiogroup"
          aria-label="Période"
          className="inline-flex rounded-xl border border-border bg-card p-1"
        >
          {PERIODS.map((item) => (
            <button
              key={item.value}
              type="button"
              role="radio"
              aria-checked={period === item.value}
              onClick={() => filter(() => setPeriod(item.value))}
              className={cn(
                "h-8 rounded-lg px-3.5 text-sm transition-all",
                period === item.value
                  ? "bg-primary font-semibold text-primary-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="relative w-full max-w-72">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setNumber(1)
            }}
            placeholder="Nom du candidat…"
            aria-label="Rechercher un candidat"
            className={cn(FILTER, "w-full pl-9")}
          />
        </div>
        <select
          value={status}
          onChange={(e) => filter(() => setStatus(e.target.value))}
          aria-label="Statut du rendez-vous"
          className={FILTER}
        >
          <option value="">Statut : tous</option>
          {Object.entries(APPOINTMENT_STATES).map(([value, state]) => (
            <option key={value} value={value}>
              {state.label}
            </option>
          ))}
        </select>
        <select
          value={program}
          onChange={(e) => filter(() => setProgram(e.target.value))}
          aria-label="Formation"
          className={FILTER}
        >
          <option value="">Toutes les formations</option>
          {programs.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-xl bg-destructive/5 px-3.5 py-2.5 text-sm text-destructive"
        >
          {error}
        </p>
      )}

      <div className="animate-in overflow-hidden rounded-2xl border border-border bg-card shadow-xs duration-500 fill-mode-both [animation-delay:200ms] fade-in">
        {page === null && (
          <div className="flex flex-col gap-3 p-5">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-14 animate-pulse rounded-xl bg-muted" />
            ))}
          </div>
        )}
        {page !== null && days.length === 0 && (
          <div className="py-12 text-center">
            <p className="font-semibold">Aucun rendez-vous pour ces filtres</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Change de période ou modifie les filtres.
            </p>
          </div>
        )}
        {days.map(([day, items], group) => (
          <section
            key={day}
            style={{ animationDelay: `${group * 60}ms` }}
            className="animate-in border-b border-border duration-500 fill-mode-both fade-in slide-in-from-bottom-2 last:border-b-0"
          >
            <h3 className="bg-muted/50 px-5 py-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              {DAY_TITLE.format(new Date(items[0].starts_at))}
            </h3>
            <ul>
              {items.map((row) => {
                const state = APPOINTMENT_STATES[row.status]
                const result = row.result ? RESULTS[row.result] : null
                const name = fullName(row)
                return (
                  <li key={row.id}>
                    <button
                      type="button"
                      onClick={() => setOpened(row.application_id)}
                      className="group flex w-full flex-wrap items-center gap-4 border-t border-border px-5 py-3.5 text-left transition-colors first:border-t-0 hover:bg-muted/40"
                    >
                      <span className="w-28 shrink-0 font-semibold text-ochre-strong tabular-nums dark:text-ochre">
                        {formatTime(row.starts_at)} – {formatTime(row.ends_at)}
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="font-semibold text-foreground">
                          {name ?? "Candidat sans nom"}
                        </span>
                        <span className="text-xs text-muted-foreground">
                          {row.program.name}
                          {row.location ? ` · ${row.location}` : ""}
                        </span>
                      </span>
                      <StateBadge status={row.application_status} />
                      <span className="flex gap-1.5">
                        <ToneChip tone={state.tone}>{state.label}</ToneChip>
                        {result && (
                          <ToneChip tone={result.tone}>{result.label}</ToneChip>
                        )}
                      </span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
        {page && (
          <Pager
            page={page.page}
            size={page.size}
            total={page.total}
            onPage={setNumber}
            noun="rendez-vous"
          />
        )}
      </div>

      <p className="flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        Lecture seule : les créneaux et les rendez-vous sont gérés par le
        responsable des entretiens. Clique sur un rendez-vous pour ouvrir le
        dossier du candidat.
      </p>

      {opened && (
        <ApplicationPanel
          applicationId={opened}
          onClose={() => setOpened(null)}
        />
      )}
    </StaffShell>
  )
}

export default function AppointmentsPage() {
  // SA-97 : rendez-vous en lecture seule pour le responsable académique (SA-5).
  return (
    <RequireRole roles={["academic_manager"]}>
      <AppointmentsContent />
    </RequireRole>
  )
}
