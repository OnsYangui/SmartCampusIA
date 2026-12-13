import { apiFetch } from "@/lib/auth"
import type { ProgramSummary } from "@/lib/catalog"

// SA-89 — client of the pre-registration API (SA-74: /applications).

export type Application = {
  id: string
  status: string // BROUILLON, then PREINSCRIT and the later states
  first_name: string | null
  last_name: string | null
  email: string
  phone: string | null
  birth_date: string | null
  city: string | null
  bac_section: string | null
  bac_average: string | null
  bac_year: number | null
  program: {
    id: string
    code: string
    name: string
    institution_id: string
  } | null
  campaign_id: string | null
  missing_fields: string[]
  created_at: string
  updated_at: string
  submitted_at: string | null
}

/** The fields sent to the API: all optional, only the fields present are saved. */
export type DraftValues = {
  first_name?: string
  last_name?: string
  phone?: string
  birth_date?: string
  city?: string
  bac_section?: string
  bac_average?: string
  bac_year?: number
  program_id?: string
}

export class ApplicationError extends Error {
  status: number
  /** Field name → message, from the 422 answers (one detail per field). */
  fields: Record<string, string>

  constructor(
    status: number,
    message: string,
    fields: Record<string, string> = {}
  ) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

async function errorOf(response: Response): Promise<ApplicationError> {
  try {
    const body = await response.json()
    const fields: Record<string, string> = {}
    if (Array.isArray(body?.details)) {
      for (const detail of body.details) {
        if (typeof detail?.field === "string") {
          fields[detail.field.replace(/^body\./, "")] = String(
            detail.message ?? ""
          )
        }
      }
    }
    const message =
      typeof body?.message === "string"
        ? body.message
        : "Une erreur est survenue."
    return new ApplicationError(response.status, message, fields)
  } catch {
    return new ApplicationError(response.status, "Une erreur est survenue.")
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await apiFetch(path, init)
  } catch {
    throw new ApplicationError(0, "Impossible de joindre le serveur.")
  }
  if (!response.ok) throw await errorOf(response)
  return response.json() as Promise<T>
}

/** The candidate's applications, the most recent first (the draft included). */
export function listApplications(): Promise<Application[]> {
  return request<Application[]>("/applications")
}

export function createDraft(values: DraftValues): Promise<Application> {
  return request<Application>("/applications", {
    method: "POST",
    body: JSON.stringify(values),
  })
}

export function saveDraft(
  id: string,
  values: DraftValues
): Promise<Application> {
  return request<Application>(`/applications/${id}`, {
    method: "PATCH",
    body: JSON.stringify(values),
  })
}

export function submitApplication(
  id: string,
  consent: boolean
): Promise<Application> {
  return request<Application>(`/applications/${id}/submit`, {
    method: "POST",
    body: JSON.stringify({ consent }),
  })
}

/** The published programmes the candidate can choose from (public API). */
export async function listPrograms(): Promise<ProgramSummary[]> {
  const page = await request<{ items: ProgramSummary[] }>("/programs?size=100")
  return page.items
}
