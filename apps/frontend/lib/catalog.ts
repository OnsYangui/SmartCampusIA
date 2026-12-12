// Public catalogue of the API (SA-20, SA-21): only published, currently valid data.

export type ProgramSummary = {
  id: string
  code: string
  name: string
  type: "licence" | "prepa" | "ingenieur" | "mastere" | "autre"
  field: string | null
  duration_years: number
  institution: { id: string; code: string; name: string }
}

export type AdmissionRequirements = {
  data_status: "verified" | "unavailable"
  bac_sections: string[] | null
  min_bac_average: string | null
  prerequisites: string | null
  source_url: string | null
  verified_on: string | null
}

export type Eligibility = {
  status: "eligible" | "not_eligible" | "undetermined"
  data_status: "verified" | "unavailable"
  checks: { criterion: "bac_section" | "min_bac_average"; met: boolean }[]
  /** Published conditions the bac alone cannot settle; the status is then `undetermined`. */
  unverified_criteria: ("bac_section" | "min_bac_average" | "prerequisites")[]
  prerequisites: string | null
  source_url: string | null
  verified_on: string | null
}

export type ProgramWithRequirements = ProgramSummary & {
  requirements: AdmissionRequirements | null
}

// The sections of the Tunisian baccalaureate.
export const BAC_SECTIONS = [
  "Mathématiques",
  "Sciences expérimentales",
  "Sciences techniques",
  "Sciences de l'informatique",
  "Économie et gestion",
  "Lettres",
  "Sport",
]

const API_INTERNAL_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000"

async function getJson<T>(path: string): Promise<T | null> {
  try {
    const response = await fetch(`${API_INTERNAL_URL}/api/v1${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    })
    return response.ok ? ((await response.json()) as T) : null
  } catch {
    return null
  }
}

/** Server only. `null` when the API cannot be reached, so the page can say so. */
export async function getCatalog(): Promise<ProgramWithRequirements[] | null> {
  const page = await getJson<{ items: ProgramSummary[] }>("/programs?size=100")
  if (!page) return null
  return Promise.all(
    page.items.map(async (program) => ({
      ...program,
      requirements: await getJson<AdmissionRequirements>(
        `/programs/${program.id}/admission-requirements`
      ),
    }))
  )
}
