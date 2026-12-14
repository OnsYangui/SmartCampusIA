"use client"

import { useEffect, useState } from "react"

import { apiFetch } from "@/lib/auth"
import {
  INDEXING,
  TRIGGERS,
  categoryLabel,
  indexingState,
  type Sync,
} from "@/lib/documents"

/** The fields of a document the panel shows (GET /documents/{id}). */
type Detail = {
  id: string
  title: string
  category: string
  source_type: string
  status: "active" | "archived"
  version: number
  published_version: number | null
  review_state: "pending" | "approved" | "published" | "rejected"
  owner: string | null
  valid_from: string | null
  valid_until: string | null
  institution_confirmed_on: string | null
  institution_confirmed_by: string | null
  last_sync: Sync | null
}

/** One line of GET /documents/{id}/history (SA-94). */
type HistoryEvent = {
  kind: "sync" | "decision"
  at: string
  version: number | null
  action: string
  trigger: Sync["trigger_type"] | null
  fragments_count: number | null
  error_message: string | null
  embedding_model: string | null
  actor_email: string | null
  reason: string | null
}

const REVIEW_LABELS: Record<Detail["review_state"], [string, string]> = {
  pending: ["À valider", "bg-warning/10 text-warning"],
  approved: ["Approuvé, non publié", "bg-secondary text-primary"],
  published: ["Publié", "bg-success/10 text-success"],
  rejected: ["Rejeté", "bg-destructive/10 text-destructive"],
}

const SYNC_TITLES: Record<string, string> = {
  succeeded: "Indexation réussie",
  failed: "Indexation échouée",
  running: "Indexation en cours",
  pending: "Indexation en attente",
}

const DECISION_TITLES: Record<string, string> = {
  approve: "Approuvé",
  publish: "Publié pour les candidats",
  reject: "Rejeté",
  confirm: "Confirmation de l'établissement",
  new_version: "Nouvelle version déposée",
  archive: "Document retiré",
  retry_indexing: "Relance de l'indexation demandée",
}

function dateTime(value: string): string {
  return new Date(value).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  })
}

function day(value: string | null): string {
  return value ? new Date(value).toLocaleDateString("fr-FR") : "…"
}

/** Colour of the dot of a history line. */
function dotTone(event: HistoryEvent): string {
  if (event.kind === "sync") {
    if (event.action === "succeeded") return "bg-success"
    if (event.action === "failed") return "bg-destructive"
    return event.action === "running" ? "bg-primary" : "bg-warning"
  }
  if (event.action === "reject" || event.action === "archive")
    return "bg-destructive"
  return event.action === "publish" ? "bg-success" : "bg-muted-foreground"
}

function eventTitle(event: HistoryEvent): string {
  const title =
    event.kind === "sync"
      ? SYNC_TITLES[event.action]
      : (DECISION_TITLES[event.action] ?? event.action)
  return event.version ? `${title} · v${event.version}` : title
}

function eventDetail(event: HistoryEvent): string {
  const parts: string[] = []
  if (event.kind === "sync") {
    if (event.trigger) parts.push(`Déclenchée par : ${TRIGGERS[event.trigger]}`)
    if (event.fragments_count !== null)
      parts.push(`${event.fragments_count} fragments`)
    if (event.embedding_model) parts.push(event.embedding_model)
  }
  if (event.reason) parts.push(`Motif : ${event.reason}`)
  if (event.actor_email) parts.push(event.actor_email)
  return parts.join(" · ")
}

/** SA-93 / SA-94 — side panel: a document's state, its last error and its history. */
export function DocumentDetail({
  documentId,
  refresh,
  onClose,
  onRetry,
  onEdit,
  onArchive,
}: {
  documentId: string
  /** Changes when the page reloads its list: the panel reloads too. */
  refresh: number
  onClose: () => void
  onRetry: (id: string) => void
  onEdit: (id: string) => void
  onArchive: (id: string) => void
}) {
  const [doc, setDoc] = useState<Detail | null>(null)
  const [history, setHistory] = useState<HistoryEvent[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.all([
      apiFetch(`/documents/${documentId}`),
      apiFetch(`/documents/${documentId}/history`),
    ])
      .then(async ([detail, events]) => {
        if (!detail.ok || !events.ok) throw new Error()
        const [d, h] = await Promise.all([detail.json(), events.json()])
        if (!cancelled) {
          setDoc(d)
          setHistory(h)
          setError(null)
        }
      })
      .catch(() => {
        if (!cancelled) setError("Impossible de charger ce document.")
      })
    return () => {
      cancelled = true
    }
  }, [documentId, refresh])

  const sync = doc?.last_sync ?? null
  const state = indexingState(sync)
  const failed = doc?.status === "active" && state === "failed"

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-deep/40">
      <button
        type="button"
        aria-label="Fermer le panneau"
        onClick={onClose}
        className="flex-1 cursor-default"
      />
      <aside
        role="dialog"
        aria-label={doc ? `Détail de ${doc.title}` : "Détail du document"}
        className="flex h-svh w-full max-w-lg flex-col overflow-y-auto border-l border-border bg-card shadow-2xl"
      >
        <header className="flex flex-col gap-3.5 border-b border-border px-7 py-5">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3.5">
              <span className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-secondary text-xs font-bold text-primary">
                {doc?.source_type === "web_page" ? "WEB" : "PDF"}
              </span>
              <div className="flex flex-col gap-1">
                <h2 className="font-heading text-xl font-semibold">
                  {doc?.title ?? "Chargement…"}
                </h2>
                {doc && (
                  <span className="text-sm text-muted-foreground">
                    {categoryLabel(doc.category)}
                    {doc.owner ? ` · ${doc.owner}` : ""}
                  </span>
                )}
              </div>
            </div>
            <button
              type="button"
              aria-label="Fermer"
              onClick={onClose}
              className="size-9 shrink-0 rounded-lg bg-muted text-muted-foreground hover:bg-accent"
            >
              ✕
            </button>
          </div>
          {doc && (
            <div className="flex flex-wrap gap-2">
              <span
                className={`rounded-full px-2.5 py-1 text-xs font-semibold ${INDEXING[state].tone}`}
              >
                Indexation : {INDEXING[state].label}
              </span>
              <span
                className={`rounded-full px-2.5 py-1 text-xs font-semibold ${REVIEW_LABELS[doc.review_state][1]}`}
              >
                {REVIEW_LABELS[doc.review_state][0]}
              </span>
              <span className="rounded-full bg-muted px-2.5 py-1 text-xs font-semibold">
                v{doc.version} ·{" "}
                {doc.published_version
                  ? `en ligne : v${doc.published_version}`
                  : "pas encore en ligne"}
              </span>
            </div>
          )}
        </header>

        <div className="flex flex-1 flex-col gap-6 px-7 py-6">
          {error && (
            <p
              role="alert"
              className="rounded-xl bg-destructive/5 px-3.5 py-2.5 text-sm text-destructive"
            >
              {error}
            </p>
          )}

          {failed && sync && (
            <section
              role="alert"
              className="flex flex-col gap-3 rounded-2xl border border-destructive/30 bg-destructive/5 p-4"
            >
              <div className="flex flex-col gap-1">
                <span className="font-semibold">
                  Le dernier traitement a échoué
                </span>
                <span className="text-sm text-destructive">
                  {sync.error_message ?? "Erreur inconnue"}
                </span>
                <span className="text-xs text-muted-foreground">
                  Version {sync.document_version} ·{" "}
                  {dateTime(sync.finished_at ?? sync.created_at)} · modèle{" "}
                  {sync.embedding_model}
                </span>
              </div>
              <p className="text-[13px] leading-relaxed text-muted-foreground">
                S&apos;il s&apos;agit d&apos;un scan, déposez une version qui
                contient du texte (OCR). Si le fichier est correct et que
                l&apos;erreur venait du service, relancez le traitement.
              </p>
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => onRetry(documentId)}
                  className="h-10 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/85"
                >
                  ↻ Relancer l&apos;indexation
                </button>
                <span className="text-xs text-muted-foreground">
                  Réservé aux responsables de l&apos;établissement et aux
                  administrateurs
                </span>
              </div>
            </section>
          )}

          {doc && (
            <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-border bg-border text-sm">
              {[
                ["Version indexée", doc.version ? `v${doc.version}` : "Aucune"],
                [
                  "Version en ligne",
                  doc.published_version
                    ? `v${doc.published_version}`
                    : "Aucune",
                ],
                [
                  "Fragments",
                  sync?.fragments_count != null
                    ? String(sync.fragments_count)
                    : "—",
                ],
                ["Modèle d'embeddings", sync?.embedding_model ?? "—"],
                [
                  "Validité",
                  doc.valid_from || doc.valid_until
                    ? `${day(doc.valid_from)} → ${day(doc.valid_until)}`
                    : "Sans limite",
                ],
                [
                  "Confirmé par l'établissement",
                  doc.institution_confirmed_on
                    ? `Oui, par ${doc.institution_confirmed_by}`
                    : "Non",
                ],
              ].map(([label, value]) => (
                <div key={label} className="flex flex-col gap-0.5 bg-card p-3">
                  <dt className="text-xs text-muted-foreground">{label}</dt>
                  <dd className="font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
          )}

          <section className="flex flex-col gap-4">
            <div className="flex items-baseline justify-between gap-3">
              <h3 className="font-heading text-lg font-semibold">
                Historique des mises à jour
              </h3>
              <span className="text-xs text-muted-foreground">
                Du plus récent au plus ancien
              </span>
            </div>
            {history.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Aucun événement enregistré.
              </p>
            ) : (
              <ol className="flex flex-col">
                {history.map((event, index) => (
                  <li
                    key={`${event.kind}-${event.at}-${index}`}
                    className="relative flex gap-3.5 pb-5 last:pb-0"
                  >
                    {index < history.length - 1 && (
                      <span
                        aria-hidden="true"
                        className="absolute top-4 left-[5px] h-full w-px bg-border"
                      />
                    )}
                    <span
                      aria-hidden="true"
                      className={`relative mt-1.5 size-[11px] shrink-0 rounded-full ring-4 ring-card ${dotTone(event)}`}
                    />
                    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <div className="flex justify-between gap-3">
                        <span className="text-sm font-semibold">
                          {eventTitle(event)}
                        </span>
                        <span className="shrink-0 text-xs text-muted-foreground">
                          {dateTime(event.at)}
                        </span>
                      </div>
                      {event.error_message && (
                        <span className="text-[13px] text-destructive">
                          {event.error_message}
                        </span>
                      )}
                      <span className="text-xs text-muted-foreground">
                        {eventDetail(event)}
                      </span>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>

        {doc?.status === "active" && (
          <footer className="flex gap-3 border-t border-border px-7 py-4">
            <button
              type="button"
              onClick={() => onEdit(documentId)}
              className="h-11 rounded-xl border border-input px-5 text-sm font-semibold hover:bg-muted"
            >
              Modifier
            </button>
            <button
              type="button"
              onClick={() => onArchive(documentId)}
              className="h-11 rounded-xl border border-destructive/40 px-5 text-sm font-semibold text-destructive hover:bg-destructive/5"
            >
              Retirer
            </button>
          </footer>
        )}
      </aside>
    </div>
  )
}
