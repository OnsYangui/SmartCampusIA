"use client"

/** SA-96 — the "Tarifs" tab: fees with their versions, publication and validity timeline. */

import { Plus } from "lucide-react"
import { useEffect, useState } from "react"

import {
  Confirm,
  Dialog,
  ErrorLine,
  Field,
  FormButtons,
  INPUT,
  Kpi,
  PRIMARY,
  SMALL,
  Segmented,
  StatusBadge,
  TD,
  TEXTAREA,
  TH,
  ValidityFields,
} from "@/components/catalog/ui"
import {
  MANAGE,
  formatDay,
  getJson,
  today,
  orNull,
  send,
  type Fee,
  type Program,
} from "@/lib/catalog-admin"
import { cn } from "@/lib/utils"

type Mode = { kind: "new" } | { kind: "edit" | "revise"; fee: Fee }

/** The academic year that starts in September of this year (or of last year before September). */
function currentAcademicYear(): string {
  const now = new Date()
  const start = now.getMonth() >= 8 ? now.getFullYear() : now.getFullYear() - 1
  return `${start}-${start + 1}`
}

function amountText(fee: Fee): string {
  const value = Number(fee.amount).toLocaleString("fr-FR", {
    maximumFractionDigits: 3,
  })
  return `${value} ${fee.currency}`
}

function sourceText(fee: Fee): string {
  const prefix = fee.replaces_id ? "Révision · " : ""
  if (fee.is_demo) return `${prefix}Démonstration, aucune source officielle`
  if (!fee.source_url) return `${prefix}Source à renseigner`
  const host = new URL(fee.source_url).hostname.replace(/^www\./, "")
  const verified = fee.verified_on
    ? `, vérifiée le ${formatDay(fee.verified_on)}`
    : ""
  return `${prefix}Source ${host}${verified}`
}

function validity(fee: Fee): string {
  if (!fee.valid_from) return "Non renseignée"
  if (fee.valid_until)
    return `${formatDay(fee.valid_from)} → ${formatDay(fee.valid_until)}`
  return `À partir du ${formatDay(fee.valid_from)}`
}

function FeeForm({
  program,
  mode,
  onClose,
  onSaved,
}: {
  program: Program
  mode: Mode
  onClose: () => void
  onSaved: () => void
}) {
  const fee = mode.kind === "new" ? null : mode.fee
  const [year, setYear] = useState(fee?.academic_year ?? currentAcademicYear())
  const [label, setLabel] = useState(fee?.label ?? "")
  const [amount, setAmount] = useState(fee ? String(Number(fee.amount)) : "")
  const [currency, setCurrency] = useState(fee?.currency ?? "TND")
  const [terms, setTerms] = useState(fee?.payment_terms ?? "")
  const [official, setOfficial] = useState(!(fee?.is_demo ?? false))
  const [sourceUrl, setSourceUrl] = useState(fee?.source_url ?? "")
  const [verifiedOn, setVerifiedOn] = useState(fee?.verified_on ?? "")
  const [from, setFrom] = useState(
    mode.kind === "revise" ? "" : (fee?.valid_from ?? "")
  )
  const [until, setUntil] = useState(
    mode.kind === "revise" ? "" : (fee?.valid_until ?? "")
  )
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    const body = {
      academic_year: year.trim(),
      label: label.trim(),
      amount,
      currency: currency.trim().toUpperCase(),
      payment_terms: orNull(terms),
      is_demo: !official,
      source_url: official ? orNull(sourceUrl) : null,
      verified_on: official ? orNull(verifiedOn) : null,
      valid_from: orNull(from),
      valid_until: orNull(until),
    }
    const result =
      mode.kind === "new"
        ? await send(`${MANAGE}/programs/${program.id}/fees`, "POST", body)
        : mode.kind === "edit"
          ? await send(`${MANAGE}/fees/${mode.fee.id}`, "PUT", body)
          : await send(`${MANAGE}/fees/${mode.fee.id}/revisions`, "POST", body)
    setBusy(false)
    if (result.ok) onSaved()
    else setError(result.error)
  }

  const title = {
    new: "Nouveau tarif",
    edit: "Modifier le tarif",
    revise: "Réviser le tarif",
  }[mode.kind]
  const subtitle =
    mode.kind === "revise"
      ? "La version publiée reste en ligne jusqu'à la publication de cette révision."
      : "Enregistré en brouillon ; il devient visible des candidats une fois publié."

  return (
    <Dialog title={title} subtitle={subtitle} onClose={onClose} wide>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-[10rem_1fr]">
          <Field label="Année universitaire">
            <input
              value={year}
              onChange={(e) => setYear(e.target.value)}
              required
              pattern="[0-9]{4}-[0-9]{4}"
              placeholder="2026-2027"
              className={INPUT}
            />
          </Field>
          <Field label="Libellé">
            <input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              required
              maxLength={150}
              placeholder="Frais de scolarité annuels"
              className={INPUT}
            />
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-[1fr_8rem]">
          <Field label="Montant">
            <input
              type="number"
              min={0.001}
              step={0.001}
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              required
              className={INPUT}
            />
          </Field>
          <Field label="Devise">
            <input
              value={currency}
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              required
              pattern="[A-Z]{3}"
              maxLength={3}
              className={INPUT}
            />
          </Field>
        </div>
        <Field label="Modalités de paiement" optional>
          <textarea
            value={terms}
            onChange={(e) => setTerms(e.target.value)}
            rows={2}
            maxLength={1000}
            className={TEXTAREA}
          />
        </Field>

        <div className="flex flex-col gap-3 rounded-2xl border border-border bg-muted/40 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-sm font-bold">Provenance</span>
            <Segmented
              value={official ? "official" : "demo"}
              options={[
                { value: "official", label: "Source officielle" },
                { value: "demo", label: "Démonstration" },
              ]}
              onChange={(value) => setOfficial(value === "official")}
              label="Provenance"
            />
          </div>
          {official ? (
            <div className="grid animate-in gap-3 fade-in sm:grid-cols-[1fr_11rem]">
              <Field label="Lien de la source (https)">
                <input
                  type="url"
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  required
                  pattern="https://.*"
                  placeholder="https://"
                  className={INPUT}
                />
              </Field>
              <Field label="Vérifiée le">
                <input
                  type="date"
                  value={verifiedOn}
                  onChange={(e) => setVerifiedOn(e.target.value)}
                  required
                  className={INPUT}
                />
              </Field>
            </div>
          ) : (
            <p className="animate-in rounded-xl bg-warning/10 px-3.5 py-2.5 text-sm text-warning fade-in">
              Une donnée de démonstration ne cite aucune source et ne pourra
              jamais être publiée.
            </p>
          )}
          <ValidityFields
            from={from}
            until={until}
            onFrom={setFrom}
            onUntil={setUntil}
          />
        </div>

        <ErrorLine message={error} />
        <FormButtons
          busy={busy}
          label={
            mode.kind === "revise"
              ? "Créer la révision"
              : "Enregistrer le brouillon"
          }
          onClose={onClose}
        />
      </form>
    </Dialog>
  )
}

/** One line per label, one bar per dated version: published versions never overlap. */
function Timeline({ fees }: { fees: Fee[] }) {
  const dated = fees.filter((fee) => fee.valid_from)
  if (dated.length === 0) return null
  const year = 365 * 24 * 3600 * 1000
  const time = (day: string) => new Date(day).getTime()
  const end = (fee: Fee) =>
    fee.valid_until ? time(fee.valid_until) : time(fee.valid_from!) + year
  const min = Math.min(...dated.map((fee) => time(fee.valid_from!)))
  const now = time(today())
  const max = Math.max(...dated.map(end), now)
  const span = max - min || year
  const pct = (value: number) => ((value - min) / span) * 100
  const labels = [...new Set(dated.map((fee) => fee.label))]
  const ticks: number[] = []
  for (
    let y = new Date(min).getFullYear();
    y <= new Date(max).getFullYear();
    y++
  ) {
    const september = new Date(y, 8, 1).getTime()
    if (september >= min && september <= max) ticks.push(september)
  }

  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-6">
      <div>
        <h3 className="font-bold">Frise de validité</h3>
        <p className="text-sm text-muted-foreground">
          Deux versions publiées d&apos;un même tarif ne se chevauchent jamais.
        </p>
      </div>
      {labels.map((label) => (
        <div key={label} className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-muted-foreground">
            {label}
          </span>
          <div className="relative h-9 rounded-lg bg-muted">
            {dated
              .filter((fee) => fee.label === label)
              .map((fee, index) => {
                const left = pct(time(fee.valid_from!))
                const width = Math.max(pct(end(fee)) - left, 2)
                return (
                  <span
                    key={fee.id}
                    title={`${fee.academic_year} · ${validity(fee)}`}
                    style={{
                      left: `${left}%`,
                      width: `${width}%`,
                      animationDelay: `${index * 80}ms`,
                    }}
                    className={cn(
                      "zoom-in-x-0 absolute inset-y-1 flex origin-left animate-in items-center overflow-hidden rounded-md px-2.5 text-xs font-semibold whitespace-nowrap duration-500 fill-mode-both fade-in",
                      fee.status === "published" && "bg-success text-white",
                      fee.status === "draft" &&
                        "bg-warning/15 text-foreground ring-1 ring-warning/50 ring-inset",
                      fee.status === "archived" &&
                        "bg-input text-muted-foreground"
                    )}
                  >
                    {fee.academic_year}
                  </span>
                )
              })}
            <span
              aria-hidden="true"
              style={{ left: `${pct(now)}%` }}
              className="absolute -inset-y-1 w-0.5 rounded-full bg-ochre"
            />
          </div>
        </div>
      ))}
      <div className="relative h-4 text-[11px] text-muted-foreground">
        {ticks.map((tick) => (
          <span
            key={tick}
            style={{ left: `${pct(tick)}%` }}
            className="absolute -translate-x-1/2 whitespace-nowrap"
          >
            Sept. {new Date(tick).getFullYear()}
          </span>
        ))}
      </div>
    </section>
  )
}

export function FeesPanel({ program }: { program: Program }) {
  const [fees, setFees] = useState<Fee[] | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [mode, setMode] = useState<Mode | null>(null)
  const [archiving, setArchiving] = useState<Fee | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    getJson<Fee[]>(`${MANAGE}/programs/${program.id}/fees`).then(
      (items) => !cancelled && setFees(items),
      (e: Error) => !cancelled && setError(e.message)
    )
    return () => {
      cancelled = true
    }
  }, [program.id, refresh])

  async function act(fee: Fee, action: "publish" | "archive") {
    setBusyId(fee.id)
    const result = await send(`${MANAGE}/fees/${fee.id}/${action}`, "POST")
    setBusyId(null)
    if (!result.ok) {
      setNotice(null)
      setError(result.error)
      return
    }
    setError(null)
    setNotice(
      action === "archive"
        ? "Tarif archivé."
        : fee.replaces_id
          ? "Révision publiée : l'ancienne version est archivée."
          : "Tarif publié : il est visible des candidats."
    )
    setRefresh((n) => n + 1)
  }

  const all = fees ?? []
  const count = (status: Fee["status"]) =>
    all.filter((fee) => fee.status === status).length
  const sorted = [...all].sort(
    (a, b) =>
      b.academic_year.localeCompare(a.academic_year) ||
      a.label.localeCompare(b.label)
  )

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold">Frais de scolarité</h2>
          <p className="max-w-2xl text-sm text-muted-foreground">
            Chaque modification d&apos;un tarif publié crée une révision ;
            l&apos;ancienne version reste en ligne jusqu&apos;à la publication
            de la nouvelle.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setMode({ kind: "new" })}
          className={PRIMARY}
        >
          <Plus className="size-4" aria-hidden="true" />
          Nouveau tarif
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <Kpi
          value={count("published")}
          label="Publié(s), visibles des candidats"
          tone="bg-success/10 text-success"
        />
        <Kpi
          value={count("draft")}
          label="Brouillon(s) à publier"
          tone="bg-warning/10 text-warning"
          delay={60}
        />
        <Kpi
          value={count("archived")}
          label="Archivé(s)"
          tone="bg-muted text-muted-foreground"
          delay={120}
        />
      </div>

      <ErrorLine message={error} />
      {notice && (
        <p
          key={notice}
          role="status"
          className="animate-in rounded-xl bg-success/10 px-3.5 py-2.5 text-sm text-success fade-in slide-in-from-top-1"
        >
          {notice}
        </p>
      )}

      <div className="overflow-x-auto rounded-2xl border border-border bg-card">
        <table className="w-full min-w-[900px] text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className={TH}>Année</th>
              <th className={TH}>Libellé</th>
              <th className={TH}>Montant</th>
              <th className={TH}>Validité</th>
              <th className={TH}>Statut</th>
              <th className={cn(TH, "text-right")}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {fees === null && (
              <tr>
                <td colSpan={6} className={TD}>
                  <div className="h-10 animate-pulse rounded-lg bg-muted" />
                </td>
              </tr>
            )}
            {sorted.map((fee, index) => {
              const busy = busyId === fee.id
              return (
                <tr
                  key={fee.id}
                  style={{ animationDelay: `${Math.min(index, 8) * 40}ms` }}
                  className={cn(
                    "animate-in transition-colors duration-300 fill-mode-both fade-in slide-in-from-bottom-1 hover:bg-muted/40",
                    fee.status === "archived" && "opacity-60"
                  )}
                >
                  <td className={cn(TD, "font-semibold whitespace-nowrap")}>
                    {fee.academic_year}
                  </td>
                  <td className={TD}>
                    <span className="flex flex-col">
                      <span className="font-semibold">{fee.label}</span>
                      <span
                        className={cn(
                          "text-xs",
                          fee.is_demo ? "text-warning" : "text-muted-foreground"
                        )}
                      >
                        {sourceText(fee)}
                      </span>
                    </span>
                  </td>
                  <td className={cn(TD, "font-semibold whitespace-nowrap")}>
                    {amountText(fee)}
                  </td>
                  <td
                    className={cn(
                      TD,
                      "whitespace-nowrap text-muted-foreground"
                    )}
                  >
                    {validity(fee)}
                  </td>
                  <td className={TD}>
                    <StatusBadge status={fee.status} />
                  </td>
                  <td className={TD}>
                    <div className="flex items-center justify-end gap-1.5">
                      {fee.status === "draft" && (
                        <>
                          <button
                            type="button"
                            onClick={() => setMode({ kind: "edit", fee })}
                            className={cn(
                              SMALL,
                              "bg-secondary text-primary hover:bg-accent dark:text-foreground"
                            )}
                          >
                            Modifier
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void act(fee, "publish")}
                            className={cn(
                              SMALL,
                              "bg-success/10 text-success hover:bg-success/20 disabled:opacity-50"
                            )}
                          >
                            Publier
                          </button>
                        </>
                      )}
                      {fee.status === "published" && (
                        <>
                          <button
                            type="button"
                            onClick={() => setMode({ kind: "revise", fee })}
                            className={cn(
                              SMALL,
                              "bg-secondary text-primary hover:bg-accent dark:text-foreground"
                            )}
                          >
                            Réviser
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => setArchiving(fee)}
                            className={cn(
                              SMALL,
                              "text-muted-foreground hover:bg-muted hover:text-foreground disabled:opacity-50"
                            )}
                          >
                            Archiver
                          </button>
                        </>
                      )}
                      {fee.status === "archived" && (
                        <span className="text-xs text-muted-foreground">
                          Historique
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
            {fees?.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className={cn(TD, "py-12 text-center text-muted-foreground")}
                >
                  Aucun tarif pour cette formation.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <Timeline fees={all} />

      {mode && (
        <FeeForm
          program={program}
          mode={mode}
          onClose={() => setMode(null)}
          onSaved={() => {
            setMode(null)
            setError(null)
            setNotice(
              mode.kind === "revise"
                ? "Révision créée en brouillon : publie-la pour remplacer la version en ligne."
                : "Tarif enregistré en brouillon."
            )
            setRefresh((n) => n + 1)
          }}
        />
      )}
      {archiving && (
        <Confirm
          title="Archiver ce tarif ?"
          text={`« ${archiving.label} » (${archiving.academic_year}) ne sera plus affiché aux candidats ni cité par l'assistant. Il reste dans l'historique.`}
          label="Archiver"
          danger
          onClose={() => setArchiving(null)}
          onConfirm={() => {
            const fee = archiving
            setArchiving(null)
            void act(fee, "archive")
          }}
        />
      )}
    </div>
  )
}
