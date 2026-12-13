"use client"

import {
  ArrowLeft,
  ArrowRight,
  Check,
  CircleAlert,
  CircleCheck,
  Loader2,
  Send,
} from "lucide-react"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { useEffect, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { Button } from "@/components/ui/button"
import {
  ApplicationError,
  createDraft,
  listApplications,
  listPrograms,
  saveDraft,
  submitApplication,
  type Application,
} from "@/lib/applications"
import { BAC_SECTIONS, type ProgramSummary } from "@/lib/catalog"
import { getMessages } from "@/lib/i18n"
import {
  ALL_FIELDS,
  EMPTY,
  LABELS,
  STEPS,
  STEP_FIELDS,
  formatDay,
  formatMoment,
  stepOf,
  toDraft,
  toForm,
  validate,
  type Errors,
  type Form,
} from "@/lib/preinscription"
import { cn } from "@/lib/utils"

const FIELD =
  "h-11 w-full rounded-xl border border-input bg-background px-3 text-[15px] outline-none transition-[border-color,box-shadow] placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:ring-4 focus-visible:ring-ring/15 disabled:opacity-70 aria-invalid:border-destructive"

const TYPES = getMessages("fr").programTypes
const BAC_LABELS = getMessages("fr").eligibility.bacSections
const SENT_LABELS: Record<string, string> = {
  PREINSCRIT: "Préinscription envoyée",
}

function Field({
  name,
  error,
  hint,
  children,
}: {
  name: keyof Form
  error?: string
  hint?: string
  children: React.ReactNode
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={`pre-${name}`} className="text-sm font-medium">
        {LABELS[name]}{" "}
        <span aria-hidden="true" className="text-destructive">
          *
        </span>
      </label>
      {children}
      {error ? (
        <p
          id={`pre-${name}-error`}
          role="alert"
          className="text-xs text-destructive"
        >
          {error}
        </p>
      ) : hint ? (
        <p className="text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  )
}

function Recap({
  form,
  email,
  program,
  onEdit,
}: {
  form: Form
  email: string
  program: string | null
  onEdit?: (step: number) => void
}) {
  const shown = (name: keyof Form): string | null => {
    const value = form[name].trim()
    if (!value) return null
    if (name === "birth_date") return formatDay(value)
    if (name === "bac_section") return BAC_LABELS[value] ?? value
    if (name === "program_id") return program
    return value
  }
  const sections: {
    title: string
    step: number
    rows: [string, string | null][]
  }[] = [
    {
      title: STEPS[0],
      step: 0,
      rows: [
        ...STEP_FIELDS[0].map((name): [string, string | null] => [
          LABELS[name],
          shown(name),
        ]),
        ["Adresse e-mail", email],
      ],
    },
    {
      title: STEPS[1],
      step: 1,
      rows: STEP_FIELDS[1].map((name): [string, string | null] => [
        LABELS[name],
        shown(name),
      ]),
    },
    {
      title: STEPS[2],
      step: 2,
      rows: [[LABELS.program_id, shown("program_id")]],
    },
  ]
  return (
    <div className="flex flex-col gap-4">
      {sections.map((section) => (
        <section key={section.title} className="rounded-2xl border p-5">
          <div className="flex items-center justify-between gap-3">
            <h3 className="font-heading font-semibold">{section.title}</h3>
            {onEdit && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onEdit(section.step)}
              >
                Modifier
              </Button>
            )}
          </div>
          <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
            {section.rows.map(([label, value]) => (
              <div key={label}>
                <dt className="text-muted-foreground">{label}</dt>
                <dd
                  className={cn(
                    "font-medium",
                    value === null && "text-destructive"
                  )}
                >
                  {value ?? "À compléter"}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </div>
  )
}

/**
 * SA-89 — the pre-registration: required information, chosen programme, then a summary before
 * sending. Each step saves the draft through the API, so the candidate can come back later.
 */
export function PreinscriptionForm() {
  const { user } = useAuth()
  const wanted = useSearchParams().get("formation")
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [programs, setPrograms] = useState<ProgramSummary[]>([])
  const [application, setApplication] = useState<Application | null>(null)
  const [form, setForm] = useState<Form>(EMPTY)
  const [step, setStep] = useState(0)
  const [errors, setErrors] = useState<Errors>({})
  const [banner, setBanner] = useState<string | null>(null)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const [applications, offered] = await Promise.all([
          listApplications(),
          listPrograms(),
        ])
        if (cancelled) return
        setPrograms(offered)
        const draft = applications.find((item) => item.status === "BROUILLON")
        const sent = applications.find((item) => item.status !== "BROUILLON")
        const chosen = offered.some((item) => item.id === wanted)
          ? wanted
          : null
        if (draft) {
          setApplication(draft)
          setForm({
            ...toForm(draft),
            ...(chosen ? { program_id: chosen } : {}),
          })
          setStep(
            draft.missing_fields.length === 0 ? 3 : stepOf(draft.missing_fields)
          )
        } else if (sent) {
          setApplication(sent)
          setForm(toForm(sent))
        } else if (chosen) {
          setForm((current) => ({ ...current, program_id: chosen }))
        }
      } catch (cause) {
        if (!cancelled) {
          setLoadError(
            cause instanceof Error ? cause.message : "Une erreur est survenue."
          )
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void load()
    return () => {
      cancelled = true
    }
  }, [wanted])

  const programName = (id: string) =>
    programs.find((item) => item.id === id)?.name ??
    application?.program?.name ??
    null

  const inputProps = (name: keyof Form) => ({
    id: `pre-${name}`,
    value: form[name],
    disabled: busy,
    className: FIELD,
    "aria-invalid": errors[name] ? true : undefined,
    "aria-describedby": errors[name] ? `pre-${name}-error` : undefined,
    onChange: (
      event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>
    ) => setForm((current) => ({ ...current, [name]: event.target.value })),
  })

  // Saves the given fields: creates the draft the first time, then updates it.
  async function persist(fields: (keyof Form)[]): Promise<Application> {
    const values = toDraft(form, fields)
    const saved =
      application && application.status === "BROUILLON"
        ? await saveDraft(application.id, values)
        : await createDraft(values)
    setApplication(saved)
    return saved
  }

  async function guarded(action: () => Promise<void>) {
    setBusy(true)
    setBanner(null)
    try {
      await action()
    } catch (cause) {
      if (cause instanceof ApplicationError) {
        const wrong = Object.keys(cause.fields)
        const found: Errors = {}
        for (const name of wrong) {
          found[name as keyof Errors] = "Valeur manquante ou invalide"
        }
        setErrors(found)
        setBanner(cause.message)
        if (wrong.some((name) => name in LABELS)) setStep(stepOf(wrong))
      } else {
        setBanner("Une erreur est survenue.")
      }
    } finally {
      setBusy(false)
    }
  }

  async function next() {
    const found = validate(form, STEP_FIELDS[step])
    setErrors(found)
    if (Object.keys(found).length > 0) return
    await guarded(async () => {
      await persist(STEP_FIELDS[step])
      setStep(step + 1)
    })
  }

  async function send() {
    const found: Errors = validate(form, ALL_FIELDS)
    if (!consent) {
      found.consent =
        "Votre accord est nécessaire pour envoyer la préinscription."
    }
    setErrors(found)
    const wrong = Object.keys(found)
    if (wrong.length > 0) {
      if (wrong.some((name) => name in LABELS)) setStep(stepOf(wrong))
      return
    }
    await guarded(async () => {
      const saved = await persist(ALL_FIELDS)
      setApplication(await submitApplication(saved.id, consent))
    })
  }

  if (loading) {
    return (
      <p
        role="status"
        className="flex items-center gap-2 text-muted-foreground"
      >
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
        Chargement de votre préinscription…
      </p>
    )
  }

  if (loadError) {
    return (
      <div
        role="alert"
        className="flex max-w-xl flex-col items-start gap-3 rounded-2xl border border-destructive/40 p-5"
      >
        <p className="flex items-start gap-2">
          <CircleAlert
            className="mt-0.5 size-4 shrink-0 text-destructive"
            aria-hidden="true"
          />
          {loadError}
        </p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          Réessayer
        </Button>
      </div>
    )
  }

  // Already sent: the summary only, nothing can be changed any more.
  if (application && application.status !== "BROUILLON") {
    return (
      <div className="flex flex-col gap-6">
        <div
          role="status"
          className="flex items-start gap-3 rounded-2xl border border-primary/25 bg-primary/5 p-5"
        >
          <CircleCheck
            className="mt-0.5 size-5 shrink-0 text-primary"
            aria-hidden="true"
          />
          <div>
            <p className="font-heading text-lg font-semibold">
              {SENT_LABELS[application.status] ?? application.status}
            </p>
            {application.submitted_at && (
              <p className="text-sm text-muted-foreground">
                Envoyée le {formatMoment(application.submitted_at)}. Vous pouvez
                suivre son état depuis votre espace candidat.
              </p>
            )}
          </div>
        </div>
        <Recap
          form={form}
          email={application.email}
          program={programName(form.program_id)}
        />
        <Button
          className="w-fit"
          nativeButton={false}
          render={<Link href="/candidat" />}
        >
          Retour à mon espace
        </Button>
      </div>
    )
  }

  const email = application?.email ?? user?.email ?? ""
  const last = step === STEPS.length - 1

  return (
    <div className="flex flex-col gap-8">
      <ol className="flex flex-wrap gap-2 text-sm" aria-label="Étapes">
        {STEPS.map((title, index) => (
          <li
            key={title}
            aria-current={index === step ? "step" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-full border px-3.5 py-1.5 font-medium",
              index === step && "border-deep bg-deep text-deep-foreground",
              index < step && "text-muted-foreground"
            )}
          >
            {index < step ? (
              <Check className="size-3.5" aria-hidden="true" />
            ) : (
              <span aria-hidden="true">{index + 1}</span>
            )}
            {title}
          </li>
        ))}
      </ol>

      {banner && (
        <p
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/8 px-4 py-3 text-sm"
        >
          <CircleAlert
            className="mt-0.5 size-4 shrink-0 text-destructive"
            aria-hidden="true"
          />
          {banner}
        </p>
      )}

      <section aria-labelledby="pre-title" className="flex flex-col gap-5">
        <h2 id="pre-title" className="font-heading text-xl font-semibold">
          {STEPS[step]}
        </h2>
        <p className="text-sm text-muted-foreground">
          Les champs marqués d&apos;une étoile (*) sont obligatoires.
        </p>

        {step === 0 && (
          <div className="grid gap-5 sm:grid-cols-2">
            <Field name="first_name" error={errors.first_name}>
              <input {...inputProps("first_name")} autoComplete="given-name" />
            </Field>
            <Field name="last_name" error={errors.last_name}>
              <input {...inputProps("last_name")} autoComplete="family-name" />
            </Field>
            <Field
              name="phone"
              error={errors.phone}
              hint="Exemple : +216 20 123 456"
            >
              <input
                {...inputProps("phone")}
                type="tel"
                autoComplete="tel"
                dir="ltr"
              />
            </Field>
            <Field name="birth_date" error={errors.birth_date}>
              <input
                {...inputProps("birth_date")}
                type="date"
                autoComplete="bday"
              />
            </Field>
            <Field name="city" error={errors.city}>
              <input {...inputProps("city")} autoComplete="address-level2" />
            </Field>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="pre-email" className="text-sm font-medium">
                Adresse e-mail du compte
              </label>
              <input
                id="pre-email"
                value={email}
                readOnly
                dir="ltr"
                className={cn(FIELD, "bg-muted/50")}
              />
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="grid gap-5 sm:grid-cols-2">
            <Field name="bac_section" error={errors.bac_section}>
              <select {...inputProps("bac_section")}>
                <option value="">Choisir…</option>
                {BAC_SECTIONS.map((section) => (
                  <option key={section} value={section}>
                    {BAC_LABELS[section] ?? section}
                  </option>
                ))}
              </select>
            </Field>
            <Field
              name="bac_average"
              error={errors.bac_average}
              hint="Sur 20, par exemple 14,25"
            >
              <input {...inputProps("bac_average")} inputMode="decimal" />
            </Field>
            <Field name="bac_year" error={errors.bac_year}>
              <input
                {...inputProps("bac_year")}
                inputMode="numeric"
                maxLength={4}
              />
            </Field>
          </div>
        )}

        {step === 2 && (
          <fieldset
            className="flex flex-col gap-3"
            aria-describedby={
              errors.program_id ? "pre-program_id-error" : undefined
            }
          >
            <legend className="mb-1 text-sm font-medium">
              {LABELS.program_id}{" "}
              <span aria-hidden="true" className="text-destructive">
                *
              </span>
            </legend>
            {programs.length === 0 && (
              <p className="text-muted-foreground">
                Aucune formation n&apos;est proposée pour le moment.
              </p>
            )}
            {programs.map((program) => {
              const selected = form.program_id === program.id
              return (
                <label
                  key={program.id}
                  className={cn(
                    "flex cursor-pointer items-start gap-3 rounded-2xl border p-4 transition-colors hover:bg-muted/50",
                    selected && "border-deep bg-deep/5"
                  )}
                >
                  <input
                    type="radio"
                    name="program"
                    value={program.id}
                    checked={selected}
                    disabled={busy}
                    onChange={() =>
                      setForm((current) => ({
                        ...current,
                        program_id: program.id,
                      }))
                    }
                    className="mt-1 size-4 shrink-0 accent-[var(--primary)]"
                  />
                  <span className="flex flex-col gap-0.5">
                    <span lang="fr" className="font-heading font-semibold">
                      {program.name}
                    </span>
                    <span className="text-sm text-muted-foreground">
                      {TYPES[program.type]} · {program.duration_years} an
                      {program.duration_years > 1 ? "s" : ""} ·{" "}
                      {program.institution.code}
                    </span>
                  </span>
                </label>
              )
            })}
            {errors.program_id && (
              <p
                id="pre-program_id-error"
                role="alert"
                className="text-xs text-destructive"
              >
                {errors.program_id}
              </p>
            )}
          </fieldset>
        )}

        {last && (
          <>
            <p className="text-sm text-muted-foreground">
              Vérifiez vos informations. Après l&apos;envoi, la préinscription
              ne pourra plus être modifiée.
            </p>
            <Recap
              form={form}
              email={email}
              program={programName(form.program_id)}
              onEdit={setStep}
            />
            <div className="flex flex-col gap-1.5">
              <label className="flex cursor-pointer items-start gap-2.5 text-sm leading-5">
                <input
                  type="checkbox"
                  checked={consent}
                  disabled={busy}
                  onChange={(event) => setConsent(event.target.checked)}
                  aria-invalid={errors.consent ? true : undefined}
                  className="mt-0.5 size-4 shrink-0 accent-[var(--primary)]"
                />
                <span>
                  J&apos;accepte que mes données soient traitées pour étudier ma
                  préinscription.{" "}
                  <Link
                    href="/confidentialite"
                    target="_blank"
                    className="text-primary underline underline-offset-2"
                  >
                    Vos données
                  </Link>
                </span>
              </label>
              {errors.consent && (
                <p role="alert" className="text-xs text-destructive">
                  {errors.consent}
                </p>
              )}
            </div>
          </>
        )}
      </section>

      <div className="flex flex-wrap justify-between gap-3">
        <Button
          type="button"
          variant="outline"
          disabled={busy || step === 0}
          onClick={() => {
            setErrors({})
            setBanner(null)
            setStep(step - 1)
          }}
        >
          <ArrowLeft aria-hidden="true" />
          Précédent
        </Button>
        {last ? (
          <Button type="button" size="lg" disabled={busy} onClick={send}>
            {busy ? (
              <Loader2 className="animate-spin" aria-hidden="true" />
            ) : (
              <Send aria-hidden="true" />
            )}
            {busy ? "Envoi en cours…" : "Envoyer ma préinscription"}
          </Button>
        ) : (
          <Button type="button" size="lg" disabled={busy} onClick={next}>
            {busy ? "Enregistrement…" : "Enregistrer et continuer"}
            {busy ? (
              <Loader2 className="animate-spin" aria-hidden="true" />
            ) : (
              <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
            )}
          </Button>
        )}
      </div>
    </div>
  )
}
