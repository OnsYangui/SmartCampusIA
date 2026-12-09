/** SA-96 — types, labels and API helpers of the catalogue management screens (/catalogue). */

import { apiFetch } from "@/lib/auth"

export type Status = "draft" | "published" | "archived"

/** What programs, specialties and subjects share: a publication status and a validity. */
export type Entry = {
  id: string
  is_active: boolean
  status: Status
  valid_from: string | null
  valid_until: string | null
}

export type Program = Entry & {
  institution_id: string
  code: string
  name: string
  type: string
  field: string | null
  duration_years: number
  description: string | null
  career_outcomes: string | null
}

export type Specialty = Entry & {
  program_id: string
  code: string
  name: string
  description: string | null
}

export type Subject = Entry & {
  program_id: string
  specialty_id: string | null
  name: string
  study_year: number
  semester: number | null
  credits: string | null
}

export type Fee = {
  id: string
  program_id: string
  academic_year: string
  label: string
  amount: string
  currency: string
  payment_terms: string | null
  is_demo: boolean
  source_url: string | null
  verified_on: string | null
  valid_from: string | null
  valid_until: string | null
  status: Status
  replaces_id: string | null
}

export type Requirements = {
  bac_sections: string[] | null
  min_bac_average: string | null
  prerequisites: string | null
  source_url: string | null
  verified_on: string | null
  is_demo: boolean
  valid_from: string | null
  valid_until: string | null
  status: Status
}

export type Institution = { id: string; code: string; name: string }

export const MANAGE = "/manage"

/** Same values as the program_type enum of the database. */
export const PROGRAM_TYPES = [
  { value: "prepa", label: "Cycle préparatoire" },
  { value: "licence", label: "Licence" },
  { value: "ingenieur", label: "Cycle ingénieur" },
  { value: "mastere", label: "Mastère" },
  { value: "autre", label: "Autre formation" },
]

export function typeLabel(value: string): string {
  return PROGRAM_TYPES.find((t) => t.value === value)?.label ?? value
}

export const STATUS: Record<Status, { label: string; tone: string }> = {
  draft: { label: "Brouillon", tone: "bg-warning/10 text-warning" },
  published: { label: "Publié", tone: "bg-success/10 text-success" },
  archived: { label: "Archivé", tone: "bg-muted text-muted-foreground" },
}

/** Today as the API writes dates (YYYY-MM-DD). */
export const today = () => new Date().toISOString().slice(0, 10)

export function formatDay(value: string): string {
  const [year, month, day] = value.slice(0, 10).split("-")
  return `${day}/${month}/${year}`
}

export function validityText(
  from: string | null,
  until: string | null
): string {
  if (!from) return "Validité à renseigner"
  if (until) return `Du ${formatDay(from)} au ${formatDay(until)}`
  return from > today()
    ? `À partir du ${formatDay(from)}`
    : `Depuis le ${formatDay(from)}`
}

/** Published and valid today: what candidates and the assistant see. */
export function isOffered(entry: {
  status: Status
  valid_from: string | null
  valid_until: string | null
}): boolean {
  const day = today()
  return (
    entry.status === "published" &&
    !!entry.valid_from &&
    entry.valid_from <= day &&
    (!entry.valid_until || entry.valid_until >= day)
  )
}

export async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json()
    if (Array.isArray(body?.details) && body.details.length > 0)
      return `${body.message} : ${body.details.map((d: { field: string }) => d.field).join(", ")}`
    if (typeof body?.message === "string") return body.message
  } catch {
    // pas de JSON : message par défaut ci-dessous
  }
  if (response.status === 403)
    return "Tu n'as pas le droit de faire cette action."
  return "Une erreur est survenue, réessaie."
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await apiFetch(path)
  if (!response.ok) throw new Error(await readError(response))
  return response.json()
}

export type Result<T> = { ok: true; data: T } | { ok: false; error: string }

/** POST / PUT / DELETE: the body of the answer, or the message to show. */
export async function send<T>(
  path: string,
  method: "POST" | "PUT" | "DELETE",
  body?: unknown
): Promise<Result<T>> {
  const response = await apiFetch(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) return { ok: false, error: await readError(response) }
  const data = response.status === 204 ? (null as T) : await response.json()
  return { ok: true, data }
}

/** Empty inputs become null, as the API expects for optional fields. */
export const orNull = (value: string) =>
  value.trim() === "" ? null : value.trim()
