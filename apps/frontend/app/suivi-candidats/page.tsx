"use client"

import { ChevronRight, Info, Search } from "lucide-react"
import { useEffect, useState } from "react"

import { ApplicationPanel } from "@/components/follow-up/application-panel"
import {
  Avatar,
  FILTER,
  FollowUpTabs,
  Pager,
  StateBadge,
  usePrograms,
  useSummary,
} from "@/components/follow-up/ui"
import { RequireRole } from "@/components/require-role"
import { StaffShell } from "@/components/staff-shell"
import { TD, TH } from "@/components/catalog/ui"
import { getJson } from "@/lib/catalog-admin"
import {
  APPLICATION_STATES,
  APPOINTMENT_STATES,
  FOLLOW_UP,
  TONE_DOT,
  TONE_TEXT,
  appointmentWhen,
  formatDate,
  formatShort,
  formatTime,
  fullName,
  initials,
  query,
  stateOf,
  type ApplicationRow,
  type Page,
} from "@/lib/follow-up"
import { cn } from "@/lib/utils"

const SIZE = 20
const PERIODS = [
  { value: "", label: "Soumis : toute la campagne" },
  { value: "7", label: "7 derniers jours" },
  { value: "30", label: "30 derniers jours" },
]

function daysAgo(days: string): string | null {
  if (!days) return null
  const date = new Date(Date.now() - Number(days) * 86_400_000)
  return date.toISOString().slice(0, 10)
}

function Kpi({
  label,
  value,
  note,
  tone,
  delay,
}: {
  label: string
  value: number | null
  note: string
  tone: string
  delay: number
}) {
  return (
    <div
      style={{ animationDelay: `${delay}ms` }}
      className="flex animate-in flex-col gap-1.5 rounded-2xl border border-border bg-card px-5 py-4 transition-all duration-500 fill-mode-both fade-in slide-in-from-bottom-3 hover:-translate-y-0.5 hover:shadow-md"
    >
      <span className="text-[13px] text-muted-foreground">{label}</span>
      <span className={cn("text-3xl font-bold tabular-nums", tone)}>
        {value ?? "…"}
      </span>
      <span className="text-xs text-muted-foreground">{note}</span>
    </div>
  )
}

function Appointment({ row }: { row: ApplicationRow }) {
  const appointment = row.appointment
  if (!appointment)
    return <span className="text-muted-foreground">Non programmé</span>
  const state = APPOINTMENT_STATES[appointment.status]
  const upcoming = new Date(appointment.ends_at) > new Date()
  return (
    <span className="flex flex-col gap-0.5">
      <span
        className={cn(
          "font-medium whitespace-nowrap",
          upcoming && "font-semibold text-ochre-strong dark:text-ochre"
        )}
      >
        {appointmentWhen(appointment)}
      </span>
      <span className="text-xs text-muted-foreground">
        {state.label}
        {appointment.location ? ` · ${appointment.location}` : ""}
      </span>
    </span>
  )
}

function FollowUpContent() {
  const summary = useSummary()
  const programs = usePrograms()
  const [page, setPage] = useState<Page<ApplicationRow> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState("")
  const [search, setSearch] = useState("")
  const [term, setTerm] = useState("")
  const [program, setProgram] = useState("")
  const [appointment, setAppointment] = useState("")
  const [period, setPeriod] = useState("")
  const [number, setNumber] = useState(1)
  const [opened, setOpened] = useState<string | null>(null)

  // The search starts when the typing stops.
  useEffect(() => {
    const timer = setTimeout(() => setTerm(search.trim()), 300)
    return () => clearTimeout(timer)
  }, [search])

  useEffect(() => {
    let cancelled = false
    const path = `${FOLLOW_UP}/applications${query({
      status,
      q: term,
      program_id: program,
      appointment,
      since: daysAgo(period),
      page: number,
      size: SIZE,
    })}`
    getJson<Page<ApplicationRow>>(path).then(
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
  }, [status, term, program, appointment, period, number])

  function filter(apply: () => void) {
    apply()
    setNumber(1)
  }

  function reset() {
    filter(() => {
      setStatus("")
      setSearch("")
      setTerm("")
      setProgram("")
      setAppointment("")
      setPeriod("")
    })
  }

  const counts = summary?.by_status ?? {}
  const total = summary ? summary.submitted + summary.drafts : null
  const decisions = ["ADMIS", "REFUSE", "INSCRIT"].reduce(
    (sum, state) => sum + (counts[state] ?? 0),
    0
  )
  const next = summary?.next_interview_at
  const chips = [
    { value: "", label: "Tous", tone: null, n: total },
    ...APPLICATION_STATES.map((state) => ({
      value: state.value,
      label: state.label,
      tone: state.tone,
      n: counts[state.value] ?? 0,
    })),
  ]
  const rows = page?.items ?? []

  return (
    <StaffShell
      title="Suivi des candidats"
      description="Les profils identifiés par l'assistant, les demandes de préinscription, leur état et les rendez-vous programmés des candidats de ton établissement."
    >
      <FollowUpTabs active="/suivi-candidats" summary={summary} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi
          label="Demandes soumises"
          value={summary?.submitted ?? null}
          note="Préinscriptions envoyées"
          tone="text-primary dark:text-foreground"
          delay={60}
        />
        <Kpi
          label="Brouillons en cours"
          value={summary?.drafts ?? null}
          note="Préinscription non envoyée"
          tone="text-warning"
          delay={120}
        />
        <Kpi
          label="Entretiens à venir"
          value={summary?.upcoming_interviews ?? null}
          note={
            next
              ? `Prochain : ${formatShort(next)}, ${formatTime(next)}`
              : "Aucun entretien prévu"
          }
          tone="text-ochre-strong dark:text-ochre"
          delay={180}
        />
        <Kpi
          label="Décisions rendues"
          value={summary ? decisions : null}
          note={`${counts.ADMIS ?? 0} admis · ${counts.REFUSE ?? 0} refusé · ${counts.INSCRIT ?? 0} inscrit`}
          tone="text-success"
          delay={240}
        />
      </div>

      <section
        aria-label="Filtrer par état"
        className="flex animate-in flex-col gap-2.5 duration-500 fill-mode-both [animation-delay:200ms] fade-in"
      >
        <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
          État du dossier
        </span>
        <div className="flex flex-wrap gap-2">
          {chips.map((chip) => {
            const on = status === chip.value
            return (
              <button
                key={chip.value || "all"}
                type="button"
                aria-pressed={on}
                onClick={() => filter(() => setStatus(chip.value))}
                className={cn(
                  "inline-flex h-9 items-center gap-2 rounded-full border px-3 text-[13px] transition-all hover:-translate-y-px",
                  on
                    ? "border-primary bg-primary font-semibold text-primary-foreground shadow-sm"
                    : "border-border bg-card text-foreground hover:border-input"
                )}
              >
                {chip.tone && (
                  <span
                    aria-hidden="true"
                    className={cn(
                      "size-2 rounded-full",
                      on ? "bg-primary-foreground" : TONE_DOT[chip.tone]
                    )}
                  />
                )}
                {chip.label}
                <span className="font-bold tabular-nums">{chip.n ?? "…"}</span>
              </button>
            )
          })}
        </div>
      </section>

      <div className="flex animate-in flex-wrap items-center gap-2.5 duration-500 fill-mode-both [animation-delay:260ms] fade-in">
        <div className="relative w-full max-w-80">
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
            placeholder="Nom, e-mail ou téléphone…"
            aria-label="Rechercher un candidat"
            className={cn(FILTER, "w-full pl-9")}
          />
        </div>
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
        <select
          value={appointment}
          onChange={(e) => filter(() => setAppointment(e.target.value))}
          aria-label="Rendez-vous"
          className={FILTER}
        >
          <option value="">Rendez-vous : tous</option>
          <option value="true">Avec rendez-vous</option>
          <option value="false">Sans rendez-vous</option>
        </select>
        <select
          value={period}
          onChange={(e) => filter(() => setPeriod(e.target.value))}
          aria-label="Période"
          className={FILTER}
        >
          {PERIODS.map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={reset}
          className="h-10 rounded-xl px-3.5 text-sm font-semibold text-primary transition-colors hover:bg-secondary dark:text-ochre"
        >
          Réinitialiser
        </button>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-xl bg-destructive/5 px-3.5 py-2.5 text-sm text-destructive"
        >
          {error}
        </p>
      )}

      <div className="animate-in overflow-hidden rounded-2xl border border-border bg-card shadow-xs duration-500 fill-mode-both [animation-delay:320ms] fade-in">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm">
            <thead className="bg-muted/50">
              <tr>
                <th className={cn(TH, "pl-5")}>Candidat</th>
                <th className={TH}>Formation</th>
                <th className={TH}>État</th>
                <th className={TH}>Mis à jour</th>
                <th className={TH}>Rendez-vous</th>
                <th className={TH}>
                  <span className="sr-only">Ouvrir</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {page === null &&
                [0, 1, 2, 3].map((i) => (
                  <tr key={i}>
                    <td colSpan={6} className={TD}>
                      <div className="h-10 animate-pulse rounded-lg bg-muted" />
                    </td>
                  </tr>
                ))}
              {rows.map((row, index) => {
                const name = fullName(row)
                const state = stateOf(row.status)
                const hint =
                  row.missing_fields.length > 0
                    ? `${row.missing_fields.length} champ${row.missing_fields.length > 1 ? "s" : ""} manquant${row.missing_fields.length > 1 ? "s" : ""}`
                    : state.hint
                return (
                  <tr
                    key={row.id}
                    onClick={() => setOpened(row.id)}
                    style={{ animationDelay: `${Math.min(index, 10) * 30}ms` }}
                    className="group animate-in cursor-pointer transition-colors duration-300 fill-mode-both fade-in slide-in-from-bottom-1 hover:bg-muted/40"
                  >
                    <td className={cn(TD, "pl-5")}>
                      <div className="flex items-center gap-3">
                        <Avatar text={initials(name)} />
                        <span className="flex min-w-0 flex-col">
                          <span className="font-semibold text-foreground">
                            {name ?? "Candidat sans nom"}
                          </span>
                          <span className="truncate text-xs text-muted-foreground">
                            {row.email ?? row.phone ?? "—"}
                          </span>
                        </span>
                      </div>
                    </td>
                    <td className={TD}>{row.program?.name ?? "—"}</td>
                    <td className={TD}>
                      <span className="flex flex-col items-start gap-1">
                        <StateBadge status={row.status} />
                        <span className={cn("text-xs", TONE_TEXT.muted)}>
                          {hint}
                        </span>
                      </span>
                    </td>
                    <td
                      className={cn(
                        TD,
                        "whitespace-nowrap text-muted-foreground"
                      )}
                    >
                      {formatDate(row.updated_at)}
                    </td>
                    <td className={TD}>
                      <Appointment row={row} />
                    </td>
                    <td className={cn(TD, "pr-5 text-right")}>
                      <button
                        type="button"
                        aria-label={`Ouvrir le dossier de ${name ?? "ce candidat"}`}
                        onClick={(e) => {
                          e.stopPropagation()
                          setOpened(row.id)
                        }}
                        className="inline-flex size-8 items-center justify-center rounded-lg border border-input text-muted-foreground transition-all group-hover:translate-x-0.5 group-hover:border-primary group-hover:text-primary dark:group-hover:border-ochre dark:group-hover:text-ochre"
                      >
                        <ChevronRight className="size-4" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                )
              })}
              {page !== null && rows.length === 0 && (
                <tr>
                  <td colSpan={6} className={cn(TD, "py-12 text-center")}>
                    <p className="animate-in font-semibold fade-in">
                      Aucun dossier ne correspond à ces filtres
                    </p>
                    <p className="mt-1 text-sm text-muted-foreground">
                      Modifie la recherche ou réinitialise les filtres.
                    </p>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {page && (
          <Pager
            page={page.page}
            size={page.size}
            total={page.total}
            onPage={setNumber}
            noun={page.total > 1 ? "dossiers" : "dossier"}
          />
        )}
      </div>

      <p className="flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        Seuls les dossiers dont la formation appartient à ton établissement
        apparaissent. Un brouillon sans formation choisie n&apos;est rattaché à
        aucun établissement : il reste invisible tant que le candidat n&apos;a
        pas choisi sa formation.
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

export default function FollowUpPage() {
  // SA-97 : le responsable académique suit les dossiers de son établissement (SA-5).
  return (
    <RequireRole roles={["academic_manager"]}>
      <FollowUpContent />
    </RequireRole>
  )
}
