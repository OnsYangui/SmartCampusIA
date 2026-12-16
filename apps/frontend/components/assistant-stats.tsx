"use client"

import { useEffect, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { StaffShell } from "@/components/staff-shell"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { apiFetch } from "@/lib/auth"

type Stats = {
  days: number
  questions: number
  statuses: Record<string, number>
  errors: Record<string, number>
  guards: Record<string, number>
  p50_ms: number
  p95_ms: number
}

type Checked = {
  id: string
  title: string
  version: number
  url: string | null
  issues: { kind: string; detail: string }[]
}

const PERIODS = [7, 30, 90]
const OUTCOMES: Record<string, string> = {
  answered: "Réponses avec sources",
  no_evidence: "Sans source officielle",
  clarification: "Demandes de précision",
  smalltalk: "Politesses",
}
const ERRORS: Record<string, string> = {
  timeout: "Délai dépassé",
  unavailable: "Modèle indisponible",
  busy: "File d'attente pleine",
}
const GUARDS: Record<string, string> = {
  injection: "Consigne adressée à l'assistant",
  prompt_leak: "Recopie des règles internes",
  unsupported_value: "Chiffre ou lien absent des sources",
  unsupported_term: "Pièce ou formation absente des sources",
  unsupported_claim: "Affirmation non confirmée par la source",
  claims_removed: "Phrases non confirmées retirées",
  no_amount: "Montant demandé absent des sources",
  off_topic: "Question hors sujet",
  off_question: "Réponse à côté de la question",
  empty_answer: "Réponse vide",
  invalid_json: "Format de réponse invalide",
  ungrounded: "Réponse non fondée",
  no_citation: "Citation valide absente",
  claim_judge: "Affirmations rejetées par le vérificateur",
}
const ISSUES: Record<string, string> = {
  placeholder_text: "Texte de remplissage",
  instructions: "Texte adressé à l'assistant",
  very_short: "Contenu très court",
  title_mismatch: "Titre différent de l'adresse",
  duplicate: "Doublon",
  expired: "Expiré : plus utilisé par l'assistant",
  expiring: "À réviser : bientôt expiré",
}

const seconds = (ms: number) =>
  `${(ms / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} s`

export function AssistantStats() {
  const { user } = useAuth()
  const [days, setDays] = useState(7)
  const [stats, setStats] = useState<Stats | null>(null)
  const [documents, setDocuments] = useState<Checked[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    const load = async (path: string) => {
      const response = await apiFetch(path)
      if (!response.ok) throw new Error(path)
      return response.json()
    }
    Promise.all([
      load(`/stats/assistant?days=${days}`),
      load("/stats/documents"),
    ])
      .then(([found, checked]) => {
        if (!current) return
        setStats(found)
        setDocuments(checked)
        setFailed(false)
      })
      .catch(() => current && setFailed(true))
    return () => {
      current = false
    }
  }, [days])

  const answered = stats?.statuses.answered ?? 0

  return (
    <StaffShell
      title="Suivi de l'assistant"
      description={
        user?.institution_id
          ? "Compteurs anonymes des questions attribuées à votre établissement ; celles qui n'en désignent aucun ne sont pas comptées."
          : "Compteurs anonymes : aucune question ni réponse n'est affichée ici."
      }
      actions={
        <div role="group" aria-label="Période" className="flex gap-1">
          {PERIODS.map((period) => (
            <Button
              key={period}
              size="sm"
              variant={period === days ? "default" : "outline"}
              aria-pressed={period === days}
              onClick={() => setDays(period)}
            >
              {period} jours
            </Button>
          ))}
        </div>
      }
    >
      {failed && (
        <p role="alert" className="text-sm text-destructive">
          Les statistiques sont indisponibles pour le moment.
        </p>
      )}
      {!stats && !failed && (
        <p aria-live="polite" className="text-sm text-muted-foreground">
          Chargement…
        </p>
      )}
      {stats && (
        <div className="flex flex-col gap-4" data-testid="assistant-stats">
          <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Tile label="Questions" value={String(stats.questions)} />
            <Tile
              label="Avec sources"
              value={
                stats.questions
                  ? `${Math.round((100 * answered) / stats.questions)} %`
                  : "—"
              }
            />
            <Tile
              label="Délai médian"
              value={stats.questions ? seconds(stats.p50_ms) : "—"}
            />
            <Tile
              label="95 % répondent en moins de"
              value={stats.questions ? seconds(stats.p95_ms) : "—"}
            />
          </dl>
          <div className="grid gap-4 lg:grid-cols-3">
            <Breakdown
              title="Issues des questions"
              counts={stats.statuses}
              labels={OUTCOMES}
            />
            <Breakdown
              title="Échecs techniques"
              counts={stats.errors}
              labels={ERRORS}
            />
            <Breakdown
              title="Motifs de refus et contrôles"
              counts={stats.guards}
              labels={GUARDS}
            />
          </div>
          <Card>
            <CardHeader>
              <CardTitle>
                Documents à vérifier ({documents?.length ?? 0})
              </CardTitle>
            </CardHeader>
            <CardContent>
              {documents?.length ? (
                <ul className="divide-y divide-border">
                  {documents.map((document) => (
                    <li key={document.id} className="py-3 text-sm">
                      <p dir="auto" className="font-medium break-words">
                        {document.title}{" "}
                        <span className="font-normal text-muted-foreground">
                          · version {document.version}
                        </span>
                      </p>
                      {document.url && (
                        <a
                          href={document.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-xs break-all text-muted-foreground underline"
                        >
                          {document.url}
                        </a>
                      )}
                      <ul className="mt-1 text-muted-foreground">
                        {document.issues.map((issue, index) => (
                          <li key={index}>
                            {ISSUES[issue.kind] ?? issue.kind}
                            {(issue.kind === "expired" ||
                              issue.kind === "expiring") &&
                              ` (${new Date(issue.detail).toLocaleDateString("fr-FR")})`}
                            {issue.kind === "duplicate" &&
                              ` de « ${issue.detail} »`}
                          </li>
                        ))}
                      </ul>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">
                  Aucun avertissement sur les documents indexés.
                </p>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </StaffShell>
  )
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-3xl font-semibold">{value}</dd>
    </div>
  )
}

/** One measure per list: a single colour, the label and the number in text. */
function Breakdown({
  title,
  counts,
  labels,
}: {
  title: string
  counts: Record<string, number>
  labels: Record<string, string>
}) {
  const rows = Object.entries(counts).sort(([, a], [, b]) => b - a)
  const largest = rows[0]?.[1] ?? 0
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">Rien sur la période.</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {rows.map(([key, count]) => (
              <li key={key} className="text-sm">
                <p className="flex justify-between gap-3">
                  <span>{labels[key] ?? "Autre"}</span>
                  <span className="tabular-nums">{count}</span>
                </p>
                <span
                  aria-hidden="true"
                  className="mt-1 block h-2 rounded-e bg-primary"
                  style={{ width: `${(100 * count) / largest}%` }}
                />
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
