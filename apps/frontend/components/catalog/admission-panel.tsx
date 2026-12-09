"use client"

/** SA-96 — the "Admission et prérequis" tab: conditions, source, validity and publication. */

import { Plus, X } from "lucide-react"
import { useEffect, useState } from "react"

import {
  Confirm,
  ErrorLine,
  Field,
  INPUT,
  OUTLINE,
  PRIMARY,
  StatusBadge,
  TEXTAREA,
  ValidityFields,
} from "@/components/catalog/ui"
import {
  MANAGE,
  formatDay,
  getJson,
  orNull,
  send,
  type Program,
  type Requirements,
  type Status,
} from "@/lib/catalog-admin"
import { cn } from "@/lib/utils"

/** Sections of the Tunisian baccalaureate, offered as suggestions. */
const BAC_SECTIONS = [
  "Mathématiques",
  "Sciences expérimentales",
  "Sciences techniques",
  "Sciences de l'informatique",
  "Économie et gestion",
  "Lettres",
  "Sport",
]

const STEPS: { status: Status; title: string; hint: string }[] = [
  { status: "draft", title: "Brouillon", hint: "Saisie et relecture" },
  {
    status: "published",
    title: "Publiées",
    hint: "Source et début de validité requis",
  },
  {
    status: "archived",
    title: "Archivées",
    hint: "Retirées du site et de l'assistant",
  },
]

const TONE: Record<Status, string> = {
  draft: "bg-warning ring-warning/20",
  published: "bg-success ring-success/20",
  archived: "bg-muted-foreground ring-muted-foreground/20",
}

function statusText(requirements: Requirements): string {
  if (requirements.status === "published")
    return requirements.valid_from
      ? `Visibles par les candidats et utilisées par l'assistant depuis le ${formatDay(requirements.valid_from)}.`
      : "Visibles par les candidats et utilisées par l'assistant."
  if (requirements.status === "archived")
    return "Retirées : l'assistant ne s'en sert plus. Enregistre une nouvelle version pour les rétablir."
  return "Pas encore visibles par les candidats ni par l'assistant."
}

function Stepper({ status }: { status: Status }) {
  const current = STEPS.findIndex((step) => step.status === status)
  return (
    <ol className="flex flex-col">
      {STEPS.map((step, index) => (
        <li key={step.status} className="flex gap-3">
          <div className="flex flex-col items-center">
            <span
              className={cn(
                "size-3.5 shrink-0 rounded-full transition-all duration-500",
                index === current && cn("ring-[5px]", TONE[status]),
                index < current && "bg-primary",
                index > current && "border-2 border-input bg-card"
              )}
            />
            {index < STEPS.length - 1 && (
              <span
                className={cn(
                  "min-h-6 w-0.5 flex-1 transition-colors duration-500",
                  index < current ? "bg-primary" : "bg-border"
                )}
              />
            )}
          </div>
          <div className="-mt-0.5 pb-4">
            <p
              className={cn(
                "text-sm",
                index === current
                  ? "font-bold text-foreground"
                  : "font-medium text-muted-foreground"
              )}
            >
              {step.title}
            </p>
            <p className="text-xs text-muted-foreground">{step.hint}</p>
          </div>
        </li>
      ))}
    </ol>
  )
}

function AdmissionForm({
  program,
  requirements,
  onSaved,
}: {
  program: Program
  requirements: Requirements
  onSaved: (requirements: Requirements) => void
}) {
  const [sections, setSections] = useState<string[]>(
    requirements.bac_sections ?? []
  )
  const [section, setSection] = useState("")
  const [average, setAverage] = useState(requirements.min_bac_average ?? "")
  const [prerequisites, setPrerequisites] = useState(
    requirements.prerequisites ?? ""
  )
  const [sourceUrl, setSourceUrl] = useState(requirements.source_url ?? "")
  const [verifiedOn, setVerifiedOn] = useState(requirements.verified_on ?? "")
  const [isDemo, setIsDemo] = useState(requirements.is_demo)
  const [from, setFrom] = useState(requirements.valid_from ?? "")
  const [until, setUntil] = useState(requirements.valid_until ?? "")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function addSection() {
    const value = section.trim()
    if (value && !sections.includes(value)) setSections([...sections, value])
    setSection("")
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    const body = {
      bac_sections: sections.length > 0 ? sections : null,
      min_bac_average: orNull(String(average)),
      prerequisites: orNull(prerequisites),
      source_url: isDemo ? null : orNull(sourceUrl),
      verified_on: isDemo ? null : orNull(verifiedOn),
      is_demo: isDemo,
      valid_from: orNull(from),
      valid_until: orNull(until),
    }
    const result = await send<Requirements>(
      `${MANAGE}/programs/${program.id}/admission-requirements`,
      "PUT",
      body
    )
    setBusy(false)
    if (!result.ok) {
      setError(result.error)
      return
    }
    setError(null)
    onSaved(result.data)
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-5 rounded-2xl border border-border bg-card p-6"
    >
      <div>
        <h2 className="text-lg font-bold">Conditions d&apos;admission</h2>
        <p className="text-sm text-muted-foreground">
          Ce que l&apos;assistant vérifie avant de dire à un candidat qu&apos;il
          est admissible.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <span className="text-sm font-semibold">
          Sections du baccalauréat acceptées{" "}
          <span className="font-normal text-muted-foreground">
            (vide = toutes)
          </span>
        </span>
        <div className="flex flex-wrap items-center gap-2">
          {sections.map((name) => (
            <span
              key={name}
              className="inline-flex animate-in items-center gap-1.5 rounded-full bg-secondary py-1 ps-3 pe-1.5 text-sm font-medium text-primary duration-300 zoom-in-90 fade-in dark:text-foreground"
            >
              {name}
              <button
                type="button"
                aria-label={`Retirer ${name}`}
                onClick={() => setSections(sections.filter((s) => s !== name))}
                className="flex size-5 items-center justify-center rounded-full transition-colors hover:bg-primary/10"
              >
                <X className="size-3" aria-hidden="true" />
              </button>
            </span>
          ))}
          <div className="flex items-center gap-1.5">
            <input
              value={section}
              onChange={(e) => setSection(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault()
                  addSection()
                }
              }}
              list="bac-sections"
              placeholder="Ajouter une section"
              aria-label="Ajouter une section"
              className="h-9 w-52 rounded-lg border border-input bg-card px-3 text-sm outline-none focus:border-ring focus:ring-4 focus:ring-ring/15"
            />
            <datalist id="bac-sections">
              {BAC_SECTIONS.filter((s) => !sections.includes(s)).map((s) => (
                <option key={s} value={s} />
              ))}
            </datalist>
            <button
              type="button"
              onClick={addSection}
              aria-label="Ajouter la section"
              className="flex size-9 items-center justify-center rounded-lg bg-secondary text-primary transition-colors hover:bg-accent dark:text-foreground"
            >
              <Plus className="size-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>

      <Field
        label="Moyenne minimale au bac (sur 20)"
        optional
        className="max-w-xs"
      >
        <input
          type="number"
          min={0}
          max={20}
          step={0.01}
          value={average}
          onChange={(e) => setAverage(e.target.value)}
          className={INPUT}
        />
      </Field>

      <Field
        label="Prérequis"
        optional
        hint="Diplômes, niveaux ou parcours attendus, tels que l'établissement les publie."
      >
        <textarea
          value={prerequisites}
          onChange={(e) => setPrerequisites(e.target.value)}
          rows={3}
          className={TEXTAREA}
        />
      </Field>

      <div className="flex flex-col gap-4 rounded-2xl border border-border bg-muted/40 p-4">
        <span className="text-sm font-bold">Source et validité</span>
        {!isDemo && (
          <div className="grid animate-in gap-3 fade-in sm:grid-cols-[1fr_11rem]">
            <Field label="Lien de la source (https)">
              <input
                type="url"
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                placeholder="https://"
                pattern="https://.*"
                className={INPUT}
              />
            </Field>
            <Field label="Vérifiée le">
              <input
                type="date"
                value={verifiedOn}
                onChange={(e) => setVerifiedOn(e.target.value)}
                className={INPUT}
              />
            </Field>
          </div>
        )}
        <ValidityFields
          from={from}
          until={until}
          onFrom={setFrom}
          onUntil={setUntil}
        />
        <label className="flex items-center gap-2.5 text-sm">
          <input
            type="checkbox"
            checked={isDemo}
            onChange={(e) => setIsDemo(e.target.checked)}
            className="size-4 accent-primary"
          />
          Donnée de démonstration (sans source officielle, jamais publiée)
        </label>
      </div>

      <ErrorLine message={error} />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] text-muted-foreground">
          Enregistrer remet les conditions en brouillon jusqu&apos;à la
          prochaine publication.
        </p>
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Enregistrement…" : "Enregistrer le brouillon"}
        </button>
      </div>
    </form>
  )
}

export function AdmissionPanel({ program }: { program: Program }) {
  const [requirements, setRequirements] = useState<Requirements | null>(null)
  const [version, setVersion] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)

  useEffect(() => {
    let cancelled = false
    getJson<Requirements>(
      `${MANAGE}/programs/${program.id}/admission-requirements`
    ).then(
      (data) => !cancelled && setRequirements(data),
      (e: Error) => !cancelled && setError(e.message)
    )
    return () => {
      cancelled = true
    }
  }, [program.id])

  async function act(action: "publish" | "archive") {
    setBusy(true)
    const result = await send<Requirements>(
      `${MANAGE}/programs/${program.id}/admission-requirements/${action}`,
      "POST"
    )
    setBusy(false)
    if (!result.ok) {
      setError(result.error)
      return
    }
    setError(null)
    setRequirements(result.data)
  }

  if (!requirements)
    return error ? (
      <ErrorLine message={error} />
    ) : (
      <div className="h-96 animate-pulse rounded-2xl bg-muted" />
    )

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
      <AdmissionForm
        key={version}
        program={program}
        requirements={requirements}
        onSaved={(saved) => {
          setRequirements(saved)
          setVersion((n) => n + 1)
        }}
      />

      <aside className="flex flex-col gap-5 rounded-2xl border border-border bg-card p-6 lg:sticky lg:top-6">
        <div className="flex flex-col gap-2">
          <h2 className="text-lg font-bold">Publication</h2>
          <div key={requirements.status} className="animate-in fade-in">
            <StatusBadge status={requirements.status} feminine />
          </div>
          <p className="text-sm text-muted-foreground">
            {statusText(requirements)}
          </p>
        </div>
        <Stepper status={requirements.status} />
        <ErrorLine message={error} />
        <div className="flex flex-col gap-2">
          <button
            type="button"
            disabled={busy || requirements.status !== "draft"}
            onClick={() => void act("publish")}
            className={PRIMARY}
          >
            Publier
          </button>
          <button
            type="button"
            disabled={busy || requirements.status === "archived"}
            onClick={() => setConfirming(true)}
            className={OUTLINE}
          >
            Archiver
          </button>
        </div>
        <p className="text-xs text-muted-foreground">
          Publier exige une source officielle et une date de début de validité.
          Une période déjà terminée est refusée.
        </p>
      </aside>

      {confirming && (
        <Confirm
          title="Archiver les conditions ?"
          text="L'assistant ne s'en servira plus pour répondre aux candidats. Elles restent dans l'historique."
          label="Archiver"
          danger
          onClose={() => setConfirming(false)}
          onConfirm={() => {
            setConfirming(false)
            void act("archive")
          }}
        />
      )}
    </div>
  )
}
