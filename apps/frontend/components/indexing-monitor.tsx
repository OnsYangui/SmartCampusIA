"use client"

import {
  Check,
  CircleAlert,
  Clock,
  LoaderCircle,
  RotateCcw,
  type LucideIcon,
} from "lucide-react"
import NextLink from "next/link"
import { useEffect, useState } from "react"

import { apiFetch } from "@/lib/auth"
import { TRIGGERS, timeAgo, type Sync } from "@/lib/documents"
import { cn } from "@/lib/utils"

/** One run of GET /stats/indexing (SA-94). */
type Run = {
  document_id: string
  title: string
  version: number
  status: Sync["status"]
  trigger: Sync["trigger_type"]
  fragments_count: number | null
  error_message: string | null
  at: string
}

type Summary = {
  embedding_model: string
  counts: Record<Sync["status"] | "never", number>
  failures: Run[]
  recent: Run[]
}

const RUN_TITLES: Record<Sync["status"], string> = {
  succeeded: "Indexation réussie",
  failed: "Indexation échouée",
  running: "Indexation démarrée",
  pending: "Indexation en attente",
}

const DOT: Record<Sync["status"], string> = {
  succeeded: "bg-success",
  failed: "bg-destructive",
  running: "bg-primary",
  pending: "bg-warning",
}

function when(value: string): string {
  const date = new Date(value)
  return date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit" })
}

function Tile({
  label,
  value,
  note,
  icon: Icon,
  tone,
}: {
  label: string
  value: number
  note: string
  icon: LucideIcon
  tone: "success" | "primary" | "warning" | "destructive"
}) {
  const colors = {
    success: ["border-t-success", "bg-success/10 text-success", ""],
    primary: ["border-t-primary", "bg-secondary text-primary", ""],
    warning: ["border-t-warning", "bg-warning/10 text-warning", "text-warning"],
    destructive: [
      "border-t-destructive",
      "bg-destructive/10 text-destructive",
      "text-destructive",
    ],
  }[tone]
  return (
    <div
      className={cn(
        "flex flex-col gap-2.5 rounded-2xl border border-t-[3px] border-border bg-card p-[18px]",
        colors[0]
      )}
    >
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-muted-foreground">
          {label}
        </span>
        <span
          className={cn(
            "flex size-[34px] items-center justify-center rounded-lg",
            colors[1]
          )}
        >
          <Icon aria-hidden="true" className="size-[18px]" />
        </span>
      </div>
      <span
        className={cn(
          "font-heading text-4xl leading-none font-semibold tabular-nums",
          value ? colors[2] : ""
        )}
      >
        {value}
      </span>
      <span className="text-xs font-semibold text-muted-foreground">
        {note}
      </span>
    </div>
  )
}

/** SA-94 — dashboard section: where the active documents stand in the vector store. */
export function IndexingMonitor() {
  const [data, setData] = useState<Summary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string[]>([])

  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    let cancelled = false
    apiFetch("/stats/indexing")
      .then(async (response) => {
        if (!response.ok) throw new Error()
        const summary: Summary = await response.json()
        if (!cancelled) {
          setData(summary)
          setError(null)
        }
      })
      .catch(() => {
        if (!cancelled)
          setError("Le suivi de l'indexation n'a pas pu être chargé.")
      })
    return () => {
      cancelled = true
    }
  }, [refresh])

  // While the worker has something to do, refresh every 10 s.
  const working = data ? data.counts.running + data.counts.pending > 0 : false
  useEffect(() => {
    if (!working) return
    const timer = setInterval(() => setRefresh((n) => n + 1), 10000)
    return () => clearInterval(timer)
  }, [working])

  async function retry(ids: string[]) {
    setBusy(ids)
    const results = await Promise.all(
      ids.map((id) => apiFetch(`/documents/${id}/reindex`, { method: "POST" }))
    )
    setBusy([])
    if (results.some((r) => !r.ok))
      setError("Certaines relances ont été refusées. Rechargez la page.")
    setRefresh((n) => n + 1)
  }

  if (!data)
    return error ? (
      <p role="alert" className="text-sm text-destructive">
        {error}
      </p>
    ) : null

  const { counts, failures, recent } = data
  const total =
    counts.succeeded +
    counts.running +
    counts.pending +
    counts.failed +
    counts.never
  const searchable = total ? Math.round((counts.succeeded / total) * 100) : 0
  const waiting = counts.pending + counts.never
  const runningRun = recent.find((r) => r.status === "running")
  const bars: [string, number, string][] = [
    ["Indexés", counts.succeeded, "bg-success"],
    ["En cours", counts.running, "bg-primary"],
    ["En attente", waiting, "bg-warning"],
    ["En échec", counts.failed, "bg-destructive"],
  ]

  return (
    <section aria-labelledby="vectorielle" className="flex flex-col gap-[18px]">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h2 id="vectorielle" className="font-heading text-2xl font-semibold">
            Suivi de la base vectorielle
          </h2>
          <p className="text-sm text-muted-foreground">
            Modèle {data.embedding_model}
            {recent[0]
              ? ` · dernier traitement ${timeAgo(recent[0].at)}`
              : ""}{" "}
            · {total} document{total > 1 ? "s" : ""} actif{total > 1 ? "s" : ""}
          </p>
        </div>
        {failures.length > 0 && (
          <div className="flex flex-col items-end gap-1">
            <button
              type="button"
              disabled={busy.length > 0}
              onClick={() => retry(failures.map((f) => f.document_id))}
              className="inline-flex h-10 items-center gap-2 rounded-xl border border-input bg-card px-4 text-sm font-semibold hover:bg-muted disabled:opacity-60"
            >
              <RotateCcw aria-hidden="true" className="size-4" />
              Relancer{" "}
              {failures.length > 1
                ? `les ${failures.length} échecs`
                : "l'échec"}
            </button>
            <span className="text-xs text-muted-foreground">
              Responsables autorisés uniquement
            </span>
          </div>
        )}
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-xl bg-destructive/5 px-3.5 py-2.5 text-sm text-destructive"
        >
          {error}
        </p>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Tile
          label="Indexés"
          value={counts.succeeded}
          note="À jour avec le modèle actuel"
          icon={Check}
          tone="success"
        />
        <Tile
          label="En cours"
          value={counts.running}
          note={
            runningRun
              ? `${runningRun.title} · v${runningRun.version}`
              : "Aucun traitement en cours"
          }
          icon={LoaderCircle}
          tone="primary"
        />
        <Tile
          label="En attente"
          value={waiting}
          note={
            counts.never
              ? `Dont ${counts.never} jamais traité${counts.never > 1 ? "s" : ""}`
              : "Dans la file du worker"
          }
          icon={Clock}
          tone="warning"
        />
        <Tile
          label="En échec"
          value={counts.failed}
          note={counts.failed ? "À corriger ou à relancer" : "Aucun échec"}
          icon={CircleAlert}
          tone="destructive"
        />
      </div>

      <div className="flex flex-col gap-2.5 rounded-2xl border border-border bg-card px-[18px] py-4">
        <div className="flex justify-between text-[13px]">
          <span className="font-semibold">
            Répartition des documents actifs
          </span>
          <span className="text-muted-foreground">
            {searchable} % utilisables par la recherche
          </span>
        </div>
        <div
          role="img"
          aria-label={bars
            .map(([l, n]) => `${n} ${l.toLowerCase()}`)
            .join(", ")}
          className="flex h-3 gap-0.5 overflow-hidden rounded-full bg-muted"
        >
          {bars.map(([label, n, color]) =>
            n ? (
              <span key={label} className={color} style={{ flex: n }} />
            ) : null
          )}
        </div>
        <div className="flex flex-wrap gap-[18px] text-xs text-muted-foreground">
          {bars.map(([label, n, color]) => (
            <span key={label} className="flex items-center gap-1.5">
              <span className={cn("size-2.5 rounded-[3px]", color)} />
              {label} {n}
            </span>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-start gap-4">
        <section className="min-w-0 flex-[3_1_520px] overflow-hidden rounded-2xl border border-border bg-card">
          <div className="flex items-center justify-between gap-3 border-b border-border px-5 py-4">
            <h3 className="font-heading text-lg font-semibold">
              Traitements en échec
            </h3>
            <NextLink
              href="/documents"
              className="text-[13px] font-semibold text-primary hover:underline"
            >
              Voir dans Documents
            </NextLink>
          </div>
          {failures.length === 0 ? (
            <p className="px-5 py-6 text-sm text-muted-foreground">
              Aucun échec : tous les documents traités sont dans la base.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-sm">
                <thead className="bg-muted/60 text-left text-xs tracking-wide text-muted-foreground uppercase">
                  <tr>
                    <th scope="col" className="w-[34%] px-5 py-3 font-semibold">
                      Document
                    </th>
                    <th scope="col" className="w-[36%] px-5 py-3 font-semibold">
                      Erreur
                    </th>
                    <th scope="col" className="w-[12%] px-5 py-3 font-semibold">
                      Date
                    </th>
                    <th
                      scope="col"
                      className="w-[18%] px-5 py-3 text-right font-semibold"
                    >
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {failures.map((run) => (
                    <tr
                      key={run.document_id}
                      className="border-t border-border"
                    >
                      <th scope="row" className="px-5 py-3.5 text-left">
                        <span className="flex flex-col gap-0.5">
                          <span className="font-semibold">{run.title}</span>
                          <span className="text-xs font-normal text-muted-foreground">
                            v{run.version} · {TRIGGERS[run.trigger]}
                          </span>
                        </span>
                      </th>
                      <td className="px-5 py-3.5 text-[13px] text-destructive">
                        {run.error_message ?? "Erreur inconnue"}
                      </td>
                      <td className="px-5 py-3.5 text-[13px] text-muted-foreground">
                        {when(run.at)}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <button
                          type="button"
                          disabled={busy.includes(run.document_id)}
                          onClick={() => retry([run.document_id])}
                          className="h-8 rounded-lg bg-primary px-3 text-xs font-semibold text-primary-foreground hover:bg-primary/85 disabled:opacity-60"
                        >
                          {busy.includes(run.document_id) ? "…" : "Relancer"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="min-w-0 flex-[2_1_340px] rounded-2xl border border-border bg-card">
          <div className="border-b border-border px-5 py-4">
            <h3 className="font-heading text-lg font-semibold">
              Historique des mises à jour
            </h3>
          </div>
          {recent.length === 0 ? (
            <p className="px-5 py-6 text-sm text-muted-foreground">
              Aucun traitement enregistré.
            </p>
          ) : (
            <ol className="flex flex-col gap-3.5 px-5 py-4">
              {recent.map((run, index) => (
                <li key={`${run.document_id}-${index}`} className="flex gap-3">
                  <span
                    aria-hidden="true"
                    className={cn(
                      "mt-[5px] size-2.5 shrink-0 rounded-full",
                      DOT[run.status]
                    )}
                  />
                  <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="text-sm font-semibold">
                      {RUN_TITLES[run.status]} · v{run.version}
                      {run.status === "succeeded" && run.fragments_count != null
                        ? ` · ${run.fragments_count} fragments`
                        : ""}
                    </span>
                    <span className="truncate text-xs text-muted-foreground">
                      {run.title} · {when(run.at)} · {TRIGGERS[run.trigger]}
                    </span>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>
    </section>
  )
}
