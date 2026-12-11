"use client"

import { Info } from "lucide-react"
import { useEffect, useState } from "react"

import { TD, TH } from "@/components/catalog/ui"
import {
  Avatar,
  FILTER,
  FollowUpTabs,
  Pager,
  ScoreBar,
  StateBadge,
  ToneChip,
  usePrograms,
  useSummary,
} from "@/components/follow-up/ui"
import { RequireRole } from "@/components/require-role"
import { StaffShell } from "@/components/staff-shell"
import { getJson } from "@/lib/catalog-admin"
import {
  CANDIDATE_STATES,
  FOLLOW_UP,
  RECOMMENDATION_STATES,
  fullName,
  initials,
  query,
  since,
  type Page,
  type ProfileRow,
} from "@/lib/follow-up"
import { cn } from "@/lib/utils"

const SIZE = 20

function ProfilesContent() {
  const summary = useSummary()
  const programs = usePrograms()
  const [page, setPage] = useState<Page<ProfileRow> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState("")
  const [program, setProgram] = useState("")
  const [recommendation, setRecommendation] = useState("")
  const [number, setNumber] = useState(1)

  useEffect(() => {
    let cancelled = false
    const path = `${FOLLOW_UP}/profiles${query({
      status,
      program_id: program,
      recommendation,
      page: number,
      size: SIZE,
    })}`
    getJson<Page<ProfileRow>>(path).then(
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
  }, [status, program, recommendation, number])

  function filter(apply: () => void) {
    apply()
    setNumber(1)
  }

  const rows = page?.items ?? []

  return (
    <StaffShell
      title="Suivi des candidats"
      description="Les profils identifiés par l'assistant, les demandes de préinscription, leur état et les rendez-vous programmés des candidats de ton établissement."
    >
      <FollowUpTabs active="/suivi-candidats/profils" summary={summary} />

      <div className="flex animate-in flex-wrap items-center gap-2.5 duration-500 fill-mode-both [animation-delay:120ms] fade-in">
        <select
          value={status}
          onChange={(e) => filter(() => setStatus(e.target.value))}
          aria-label="Étape du profilage"
          className={FILTER}
        >
          <option value="">Profilage : toutes les étapes</option>
          {Object.entries(CANDIDATE_STATES).map(([value, state]) => (
            <option key={value} value={value}>
              {state.label}
            </option>
          ))}
        </select>
        <select
          value={program}
          onChange={(e) => filter(() => setProgram(e.target.value))}
          aria-label="Formation recommandée"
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
          value={recommendation}
          onChange={(e) => filter(() => setRecommendation(e.target.value))}
          aria-label="Recommandation"
          className={FILTER}
        >
          <option value="">Recommandation : toutes</option>
          {Object.entries(RECOMMENDATION_STATES).map(([value, label]) => (
            <option key={value} value={value}>
              {label.charAt(0).toUpperCase() + label.slice(1)}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() =>
            filter(() => {
              setStatus("")
              setProgram("")
              setRecommendation("")
            })
          }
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

      <div className="animate-in overflow-hidden rounded-2xl border border-border bg-card shadow-xs duration-500 fill-mode-both [animation-delay:200ms] fade-in">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm">
            <thead className="bg-muted/50">
              <tr>
                <th className={cn(TH, "pl-5")}>Profil</th>
                <th className={TH}>Bac</th>
                <th className={TH}>Formation recommandée</th>
                <th className={TH}>Compatibilité</th>
                <th className={TH}>Préinscription</th>
                <th className={cn(TH, "pr-5")}>Dernière activité</th>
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
                const state = CANDIDATE_STATES[row.status] ?? {
                  label: row.status,
                  tone: "muted" as const,
                }
                const score = Number(row.recommendation.score ?? 0)
                return (
                  <tr
                    key={row.candidate_id}
                    style={{ animationDelay: `${Math.min(index, 10) * 30}ms` }}
                    className="animate-in transition-colors duration-300 fill-mode-both fade-in slide-in-from-bottom-1 hover:bg-muted/40"
                  >
                    <td className={cn(TD, "pl-5")}>
                      <div className="flex items-center gap-3">
                        <Avatar
                          text={name ? initials(name) : "?"}
                          dashed={!name}
                        />
                        <span className="flex flex-col gap-1">
                          <span className="font-semibold text-foreground">
                            {name ?? `Visiteur ${row.reference}`}
                          </span>
                          <ToneChip tone={state.tone} className="self-start">
                            {state.label}
                          </ToneChip>
                        </span>
                      </div>
                    </td>
                    <td className={TD}>
                      <span className="flex flex-col">
                        <span className="font-medium">
                          {row.bac_section ?? "—"}
                        </span>
                        <span className="text-xs text-muted-foreground">
                          {row.bac_average
                            ? `${Number(row.bac_average).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} / 20`
                            : "Moyenne inconnue"}
                        </span>
                      </span>
                    </td>
                    <td className={TD}>
                      <span className="flex flex-col">
                        <span className="font-medium">
                          {row.recommendation.program.name}
                        </span>
                        <span className="text-xs text-muted-foreground">
                          Recommandation{" "}
                          {RECOMMENDATION_STATES[row.recommendation.status]}
                        </span>
                      </span>
                    </td>
                    <td className={TD}>
                      {row.recommendation.score ? (
                        <span className="flex items-center gap-2.5">
                          <ScoreBar score={score} delay={200 + index * 40} />
                          <span className="font-semibold tabular-nums">
                            {Math.round(score)} %
                          </span>
                        </span>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>
                    <td className={TD}>
                      {row.application_status ? (
                        <StateBadge status={row.application_status} />
                      ) : (
                        <span className="text-muted-foreground">
                          Pas encore préinscrit
                        </span>
                      )}
                    </td>
                    <td
                      className={cn(
                        TD,
                        "pr-5 whitespace-nowrap text-muted-foreground"
                      )}
                    >
                      {since(row.last_activity_at)}
                    </td>
                  </tr>
                )
              })}
              {page !== null && rows.length === 0 && (
                <tr>
                  <td colSpan={6} className={cn(TD, "py-12 text-center")}>
                    <p className="font-semibold">
                      Aucun profil ne correspond à ces filtres
                    </p>
                    <p className="mt-1 text-sm text-muted-foreground">
                      Modifie les filtres ou réinitialise-les.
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
            noun={page.total > 1 ? "profils" : "profil"}
          />
        )}
      </div>

      <p className="flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        Un profil apparaît dès que l&apos;assistant recommande une formation de
        ton établissement. Le nom reste masqué tant que le candidat ne l&apos;a
        pas donné : il est alors désigné par sa référence.
      </p>
    </StaffShell>
  )
}

export default function ProfilesPage() {
  // SA-97 : les profils identifiés par l'assistant, pour le responsable académique (SA-5).
  return (
    <RequireRole roles={["academic_manager"]}>
      <ProfilesContent />
    </RequireRole>
  )
}
