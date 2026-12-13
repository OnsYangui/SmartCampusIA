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

// ---- SA-86: the sheet of one programme (programme, admission, fees and payment terms).

export type PathwayOut = {
  program: { id: string; code: string; name: string }
  conditions: string | null
}

export type ProgramDetail = ProgramSummary & {
  description: string | null
  prerequisites: string | null
  career_outcomes: string | null
  pathways: PathwayOut[]
}

export type Specialty = {
  id: string
  code: string
  name: string
  description: string | null
}

export type Subject = {
  id: string
  name: string
  specialty_id: string | null
  study_year: number
  semester: number | null
  credits: string | null
}

export type Fee = {
  academic_year: string
  label: string
  amount: string
  currency: string
  payment_terms: string | null
  source_url: string | null
  verified_on: string | null
}

export type FeeList = {
  data_status: "verified" | "unavailable"
  items: Fee[]
}

export type ProgramSheet = {
  program: ProgramDetail
  specialties: Specialty[]
  subjects: Subject[]
  fees: FeeList
  requirements: AdmissionRequirements | null
}

async function request<T>(
  path: string
): Promise<{ status: number; data: T | null }> {
  try {
    const response = await fetch(`${API_INTERNAL_URL}/api/v1${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    })
    return {
      status: response.status,
      data: response.ok ? ((await response.json()) as T) : null,
    }
  } catch {
    return { status: 0, data: null }
  }
}

// The API answers by pages of 100 at most: read them all (a programme has a few hundred subjects).
async function getSubjects(id: string): Promise<Subject[]> {
  const subjects: Subject[] = []
  for (let page = 1; page <= 5; page++) {
    const result = await request<{ items: Subject[]; total: number }>(
      `/programs/${id}/subjects?size=100&page=${page}`
    )
    if (!result.data) break
    subjects.push(...result.data.items)
    if (subjects.length >= result.data.total) break
  }
  return subjects
}

/** Server only. "missing" for an unknown or unpublished programme, "unavailable" if the API is down. */
export async function getProgramSheet(
  id: string
): Promise<ProgramSheet | "missing" | "unavailable"> {
  const program = await request<ProgramDetail>(`/programs/${id}`)
  if (program.status === 404 || program.status === 422) return "missing"
  if (!program.data) return "unavailable"
  const [specialties, fees, requirements, subjects] = await Promise.all([
    request<Specialty[]>(`/programs/${id}/specialties`),
    request<FeeList>(`/programs/${id}/fees`),
    request<AdmissionRequirements>(`/programs/${id}/admission-requirements`),
    getSubjects(id),
  ])
  return {
    program: program.data,
    specialties: specialties.data ?? [],
    subjects,
    fees: fees.data ?? { data_status: "unavailable", items: [] },
    requirements: requirements.data,
  }
}
