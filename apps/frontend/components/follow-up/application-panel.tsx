"use client"

/** SA-97 — the whole application of a candidate, in a side panel (read only). */

import { X } from "lucide-react"
import { useEffect, useState } from "react"

import {
  Avatar,
  ScoreBar,
  StateBadge,
  ToneChip,
} from "@/components/follow-up/ui"
import { getJson } from "@/lib/catalog-admin"
import {
  ACTORS,
  APPOINTMENT_STATES,
  FIELDS,
  FOLLOW_UP,
  LANGUAGES,
  RECOMMENDATION_STATES,
  RESULTS,
  formatDate,
  formatLong,
  formatTime,
  fullName,
  initials,
  stateOf,
  type ApplicationDetail,
  type Appointment,
} from "@/lib/follow-up"
import { cn } from "@/lib/utils"

type Tab = "dossier" | "history"

const SECTION =
  "flex animate-in flex-col gap-3.5 rounded-2xl border border-border bg-card px-5 py-4 duration-500 fill-mode-both fade-in slide-in-from-bottom-2"
const SECTION_TITLE =
  "text-xs font-semibold tracking-[0.06em] text-muted-foreground uppercase"

function Item({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm font-medium text-foreground">{value ?? "—"}</dd>
    </div>
  )
}

function AppointmentCard({ appointment }: { appointment: Appointment }) {
  const state = APPOINTMENT_STATES[appointment.status]
  const result = appointment.result ? RESULTS[appointment.result] : null
  const start = new Date(appointment.starts_at)
  return (
    <div className="flex items-center gap-4">
      <div className="w-15 shrink-0 overflow-hidden rounded-xl border border-border bg-card text-center">
        <div className="bg-deep py-0.5 text-[11px] font-semibold tracking-wide text-deep-foreground uppercase">
          {start.toLocaleDateString("fr-FR", { month: "short" })}
        </div>
        <div className="py-1 text-2xl font-bold text-primary dark:text-foreground">
          {start.getDate()}
        </div>
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="font-semibold first-letter:uppercase">
          {formatLong(appointment.starts_at)} ·{" "}
          {formatTime(appointment.starts_at)} –{" "}
          {formatTime(appointment.ends_at)}
        </span>
        <span className="text-sm text-muted-foreground">
          {appointment.location ?? "Lieu à préciser"}
        </span>
      </div>
      <div className="flex flex-col items-end gap-1.5">
        <ToneChip tone={state.tone}>{state.label}</ToneChip>
        {result && <ToneChip tone={result.tone}>{result.label}</ToneChip>}
      </div>
    </div>
  )
}

function Dossier({ detail }: { detail: ApplicationDetail }) {
  const [next, ...others] = detail.appointments
  const tags = [
    ...(detail.preferred_subjects ?? []),
    ...(detail.interests ?? []),
  ]
  const score = detail.recommendation?.score
  return (
    <div className="flex flex-col gap-4">
      <section
        className={cn(
          SECTION,
          "border-ochre/45 bg-[color-mix(in_srgb,var(--ochre)_7%,var(--card))]"
        )}
      >
        <h3 className={SECTION_TITLE}>Rendez-vous programmé</h3>
        {next ? (
          <AppointmentCard appointment={next} />
        ) : (
          <p className="text-sm text-muted-foreground">
            Aucun rendez-vous pour l&apos;instant. Il sera proposé par le
            responsable des entretiens une fois l&apos;orientation validée.
          </p>
        )}
        {others.length > 0 && (
          <ul className="flex flex-col gap-3 border-t border-border pt-3">
            {others.map((appointment) => (
              <li key={appointment.id}>
                <AppointmentCard appointment={appointment} />
              </li>
            ))}
          </ul>
        )}
        <p className="text-xs text-muted-foreground">
          Lecture seule : les créneaux et les rendez-vous sont gérés par le
          responsable des entretiens.
        </p>
      </section>

      <section className={cn(SECTION, "[animation-delay:60ms]")}>
        <h3 className={SECTION_TITLE}>Identité et coordonnées</h3>
        <dl className="grid gap-x-5 gap-y-3.5 sm:grid-cols-2">
          <Item label="E-mail" value={detail.email} />
          <Item label="Téléphone" value={detail.phone} />
          <Item
            label="Date de naissance"
            value={detail.birth_date && formatDate(detail.birth_date)}
          />
          <Item label="Ville" value={detail.city} />
          <Item
            label="Langue préférée"
            value={
              detail.preferred_language &&
              (LANGUAGES[detail.preferred_language] ??
                detail.preferred_language)
            }
          />
          <Item
            label="Consentement"
            value={
              detail.consent_accepted_at
                ? `Accepté le ${formatDate(detail.consent_accepted_at)} (${detail.consent_version})`
                : "Pas encore donné"
            }
          />
        </dl>
        {detail.missing_fields.length > 0 && (
          <p className="rounded-xl bg-warning/10 px-3.5 py-2.5 text-sm text-warning">
            Brouillon incomplet. Il manque :{" "}
            {detail.missing_fields
              .map((field) => FIELDS[field] ?? field)
              .join(", ")}
            .
          </p>
        )}
      </section>

      <section className={cn(SECTION, "[animation-delay:120ms]")}>
        <h3 className={SECTION_TITLE}>Profil identifié par l&apos;assistant</h3>
        <dl className="grid gap-x-5 gap-y-3.5 sm:grid-cols-3">
          <Item label="Section du bac" value={detail.bac_section} />
          <Item
            label="Moyenne"
            value={
              detail.bac_average &&
              `${Number(detail.bac_average).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} / 20`
            }
          />
          <Item label="Année" value={detail.bac_year} />
        </dl>
        {tags.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {tags.map((tag) => (
              <span
                key={tag}
                className="rounded-full bg-secondary px-2.5 py-1 text-xs text-primary dark:text-foreground"
              >
                {tag}
              </span>
            ))}
          </div>
        )}
        {detail.career_goals && (
          <p className="text-sm">
            <span className="text-muted-foreground">Projet : </span>
            {detail.career_goals}
          </p>
        )}
      </section>

      <section className={cn(SECTION, "[animation-delay:180ms]")}>
        <h3 className={SECTION_TITLE}>Formation demandée et recommandation</h3>
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="font-semibold">
              {detail.program?.name ?? "Formation non choisie"}
            </span>
            <span className="text-[13px] text-muted-foreground">
              {[detail.program?.code, detail.campaign_name]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </div>
          {score && (
            <div className="flex flex-col items-end gap-1">
              <span className="text-[13px] text-muted-foreground">
                Compatibilité{" "}
                <strong className="text-foreground">
                  {Math.round(Number(score))} %
                </strong>
              </span>
              <ScoreBar score={Number(score)} delay={300} className="w-30" />
            </div>
          )}
        </div>
        {detail.recommendation ? (
          <p className="text-sm leading-relaxed text-muted-foreground">
            « {detail.recommendation.justification} » · Recommandation{" "}
            {RECOMMENDATION_STATES[detail.recommendation.status]}
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            Aucune recommandation de l&apos;assistant pour cette formation.
          </p>
        )}
      </section>
    </div>
  )
}

function History({ detail }: { detail: ApplicationDetail }) {
  if (detail.history.length === 0)
    return (
      <p className="text-sm text-muted-foreground">
        Aucun changement d&apos;état enregistré.
      </p>
    )
  return (
    <div className="flex flex-col gap-4">
      <ol className="flex flex-col">
        {detail.history.map((step, index) => {
          const last = index === detail.history.length - 1
          return (
            <li
              key={`${step.created_at}-${step.to_state}`}
              style={{ animationDelay: `${index * 60}ms` }}
              className="relative flex animate-in gap-4 pb-6 duration-500 fill-mode-both fade-in slide-in-from-bottom-2"
            >
              {!last && (
                <span
                  aria-hidden="true"
                  className="absolute top-4.5 bottom-0 left-[5px] w-0.5 bg-border"
                />
              )}
              <span
                aria-hidden="true"
                className={cn(
                  "mt-1 size-3 shrink-0 rounded-full",
                  index === 0
                    ? "bg-ochre ring-4 ring-ochre/25"
                    : "border-2 border-primary bg-card dark:border-foreground"
                )}
              />
              <div className="flex flex-col gap-0.5">
                <span className="font-semibold">
                  {stateOf(step.to_state).label}
                </span>
                <span className="text-[13px] text-muted-foreground">
                  {formatDate(step.created_at)} · {formatTime(step.created_at)}{" "}
                  · {ACTORS[step.actor] ?? step.actor}
                  {step.reason ? ` · ${step.reason}` : ""}
                </span>
              </div>
            </li>
          )
        })}
      </ol>
      <p className="text-xs text-muted-foreground">
        Historique tiré du journal des transitions (lecture seule).
      </p>
    </div>
  )
}

export function ApplicationPanel({
  applicationId,
  onClose,
}: {
  applicationId: string
  onClose: () => void
}) {
  const [detail, setDetail] = useState<ApplicationDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>("dossier")

  useEffect(() => {
    let cancelled = false
    getJson<ApplicationDetail>(
      `${FOLLOW_UP}/applications/${applicationId}`
    ).then(
      (data) => !cancelled && setDetail(data),
      (e: Error) => !cancelled && setError(e.message)
    )
    return () => {
      cancelled = true
    }
  }, [applicationId])

  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose()
    window.addEventListener("keydown", close)
    return () => window.removeEventListener("keydown", close)
  }, [onClose])

  const name = detail ? fullName(detail) : null
  const tabs: { value: Tab; label: string }[] = [
    { value: "dossier", label: "Dossier" },
    { value: "history", label: "Historique des états" },
  ]

  return (
    <div className="fixed inset-0 z-60 flex justify-end">
      <div
        className="absolute inset-0 animate-in bg-deep/40 duration-300 fade-in"
        onClick={onClose}
      />
      <aside
        role="dialog"
        aria-label={name ? `Dossier de ${name}` : "Dossier du candidat"}
        className="relative flex h-full w-full max-w-150 animate-in flex-col bg-background shadow-2xl duration-500 ease-out fade-in slide-in-from-right-14"
      >
        <header className="flex flex-col gap-4 border-b border-border bg-card px-7 pt-6">
          <div className="flex items-start gap-3.5">
            <Avatar
              text={detail ? initials(name) : "…"}
              className="size-13 bg-deep text-base text-deep-foreground ring-2 ring-ochre ring-offset-2 ring-offset-card dark:text-deep-foreground"
            />
            <div className="flex min-w-0 flex-1 flex-col gap-1.5">
              <h2 className="font-heading text-2xl font-semibold text-primary dark:text-foreground">
                {detail ? (name ?? "Candidat sans nom") : "Chargement…"}
              </h2>
              {detail && (
                <div className="flex flex-wrap items-center gap-2">
                  <StateBadge status={detail.status} />
                  <span className="text-[13px] text-muted-foreground">
                    {detail.program?.name ?? "Formation non choisie"}
                    {detail.submitted_at
                      ? ` · soumis le ${formatDate(detail.submitted_at)}`
                      : " · non soumis"}
                  </span>
                </div>
              )}
            </div>
            <button
              type="button"
              aria-label="Fermer"
              onClick={onClose}
              className="flex size-10 shrink-0 items-center justify-center rounded-xl border border-border text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            >
              <X className="size-4.5" aria-hidden="true" />
            </button>
          </div>
          <div role="tablist" className="flex gap-1">
            {tabs.map((item) => (
              <button
                key={item.value}
                type="button"
                role="tab"
                aria-selected={tab === item.value}
                onClick={() => setTab(item.value)}
                className={cn(
                  "relative h-11 px-3.5 text-sm transition-colors",
                  tab === item.value
                    ? "font-semibold text-primary dark:text-foreground"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                {item.label}
                {tab === item.value && (
                  <span
                    aria-hidden="true"
                    className="absolute inset-x-2.5 -bottom-px h-0.5 animate-in rounded-full bg-primary duration-300 fade-in dark:bg-ochre"
                  />
                )}
              </button>
            ))}
          </div>
        </header>

        <div className="flex-1 overflow-y-auto px-7 py-6">
          {error && (
            <p
              role="alert"
              className="rounded-xl bg-destructive/5 px-3.5 py-2.5 text-sm text-destructive"
            >
              {error}
            </p>
          )}
          {!detail && !error && (
            <div className="flex flex-col gap-4">
              {[0, 1, 2].map((i) => (
                <div
                  key={i}
                  className="h-32 animate-pulse rounded-2xl bg-muted"
                />
              ))}
            </div>
          )}
          {detail && tab === "dossier" && <Dossier detail={detail} />}
          {detail && tab === "history" && <History detail={detail} />}
        </div>
      </aside>
    </div>
  )
}
