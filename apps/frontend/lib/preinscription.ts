import type { Application, DraftValues } from "@/lib/applications"

// SA-89 — what the pre-registration form holds, checks and sends. No React here.

export type Form = {
  first_name: string
  last_name: string
  phone: string
  birth_date: string
  city: string
  bac_section: string
  bac_average: string
  bac_year: string
  program_id: string
}

export type Errors = Partial<Record<keyof Form | "consent", string>>

export const EMPTY: Form = {
  first_name: "",
  last_name: "",
  phone: "",
  birth_date: "",
  city: "",
  bac_section: "",
  bac_average: "",
  bac_year: "",
  program_id: "",
}

export const STEPS = [
  "Informations personnelles",
  "Baccalauréat",
  "Formation",
  "Récapitulatif",
] as const

// The fields collected by each step, in the order of the API's `missing_fields`.
export const STEP_FIELDS: (keyof Form)[][] = [
  ["first_name", "last_name", "phone", "birth_date", "city"],
  ["bac_section", "bac_average", "bac_year"],
  ["program_id"],
  [],
]

export const ALL_FIELDS = STEP_FIELDS.flat()

export const LABELS: Record<keyof Form, string> = {
  first_name: "Prénom",
  last_name: "Nom",
  phone: "Téléphone",
  birth_date: "Date de naissance",
  city: "Ville",
  bac_section: "Section du baccalauréat",
  bac_average: "Moyenne du baccalauréat",
  bac_year: "Année d'obtention du baccalauréat",
  program_id: "Formation choisie",
}

const PHONE = /^\+?[0-9][0-9 ]{7,19}$/
const AVERAGE = /^\d{1,2}([.,]\d{1,2})?$/

/** Checks the given fields the way the API does; one message per wrong field. */
export function validate(
  form: Form,
  fields: (keyof Form)[],
  today = new Date().toISOString().slice(0, 10)
): Errors {
  const errors: Errors = {}
  for (const name of fields) {
    const value = form[name].trim()
    if (!value) {
      errors[name] = "Champ obligatoire"
      continue
    }
    if (
      ["first_name", "last_name", "city"].includes(name) &&
      value.length > 100
    ) {
      errors[name] = "100 caractères au maximum"
    }
    if (name === "phone" && !PHONE.test(value)) {
      errors.phone = "Numéro invalide (ex. +216 20 123 456)"
    }
    if (name === "birth_date" && value >= today) {
      errors.birth_date = "La date de naissance doit être dans le passé"
    }
    if (
      name === "bac_average" &&
      (!AVERAGE.test(value) || Number(value.replace(",", ".")) > 20)
    ) {
      errors.bac_average = "Entrez une moyenne entre 0 et 20 (ex. 14,25)"
    }
    if (name === "bac_year") {
      const year = Number(value)
      if (!/^\d{4}$/.test(value) || year < 1990 || year > 2100) {
        errors.bac_year = "Entrez une année entre 1990 et 2100"
      }
    }
  }
  return errors
}

/** The body of the API call: only the filled fields, in the types the API expects. */
export function toDraft(form: Form, fields: (keyof Form)[]): DraftValues {
  const values: DraftValues = {}
  for (const name of fields) {
    const raw = form[name].trim()
    if (!raw) continue
    if (name === "bac_year") values.bac_year = Number(raw)
    else if (name === "bac_average") {
      values.bac_average = Number(raw.replace(",", ".")).toFixed(2)
    } else values[name] = raw
  }
  return values
}

/** The form filled from what the API saved. */
export function toForm(application: Application): Form {
  return {
    first_name: application.first_name ?? "",
    last_name: application.last_name ?? "",
    phone: application.phone ?? "",
    birth_date: application.birth_date ?? "",
    city: application.city ?? "",
    bac_section: application.bac_section ?? "",
    bac_average: application.bac_average
      ? String(Number(application.bac_average)).replace(".", ",")
      : "",
    bac_year: application.bac_year ? String(application.bac_year) : "",
    program_id: application.program?.id ?? "",
  }
}

/** The first step that collects one of these fields (0 if none does). */
export function stepOf(fields: string[]): number {
  const index = STEP_FIELDS.findIndex((names) =>
    names.some((name) => fields.includes(name))
  )
  return index === -1 ? 0 : index
}

/** "2005-04-12" → "12 avril 2005", without any time-zone shift. */
export function formatDay(value: string): string {
  const [year, month, day] = value.slice(0, 10).split("-").map(Number)
  return new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" }).format(
    new Date(year, month - 1, day)
  )
}

export function formatMoment(value: string): string {
  return new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" }).format(
    new Date(value)
  )
}
