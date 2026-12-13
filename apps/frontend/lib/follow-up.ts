/** SA-97 — types, labels and helpers of the candidates follow-up board (/suivi-candidats). */

export const FOLLOW_UP = "/follow-up"

export type ProgramChoice = {
  id: string
  code: string
  name: string
  institution_id: string
}

/** An interview appointment, read only (SA-75 manages them), without the observations. */
export type Appointment = {
  id: string
  starts_at: string
  ends_at: string
  location: string | null
  status: "proposed" | "accepted" | "declined" | "cancelled" | "done"
  result: "admitted" | "refused" | "more_info" | null
}

export type Recommendation = {
  id: string
  program: ProgramChoice
  score: string | null
  status: "proposed" | "validated" | "adjusted"
  justification: string
}

export type ApplicationRow = {
  id: string
  candidate_id: string
  status: string
  first_name: string | null
  last_name: string | null
  email: string | null
  phone: string | null
  program: ProgramChoice | null
  missing_fields: string[]
  created_at: string
  updated_at: string
  submitted_at: string | null
  appointment: Appointment | null
}

export type Transition = {
  from_state: string | null
  to_state: string
  actor: string
  reason: string | null
  created_at: string
}

export type ApplicationDetail = {
  id: string
  candidate_id: string
  status: string
  first_name: string | null
  last_name: string | null
  email: string
  phone: string | null
  birth_date: string | null
  city: string | null
  bac_section: string | null
  bac_average: string | null
  bac_year: number | null
  program: ProgramChoice | null
  missing_fields: string[]
  submitted_at: string | null
  preferred_language: string | null
  preferred_subjects: string[] | null
  interests: string[] | null
  career_goals: string | null
  campaign_name: string | null
  consent_version: string | null
  consent_accepted_at: string | null
  recommendation: Recommendation | null
  appointments: Appointment[]
  history: Transition[]
}

export type ProfileRow = {
  candidate_id: string
  reference: string
  status: string
  first_name: string | null
  last_name: string | null
  preferred_language: string | null
  bac_section: string | null
  bac_average: string | null
  last_activity_at: string
  recommendation: Recommendation
  application_status: string | null
}

export type AppointmentRow = Appointment & {
  application_id: string
  application_status: string
  first_name: string | null
  last_name: string | null
  program: ProgramChoice
}

export type Summary = {
  by_status: Record<string, number>
  submitted: number
  drafts: number
  profiles: number
  appointments: number
  upcoming_interviews: number
  next_interview_at: string | null
}

export type Page<T> = { items: T[]; total: number; page: number; size: number }

/** Tones of the theme: primary, ochre (interview), warning, success, danger, muted. */
export type Tone =
  "primary" | "ochre" | "warning" | "success" | "danger" | "muted"

export const TONE_TEXT: Record<Tone, string> = {
  primary: "text-primary",
  ochre: "text-ochre-strong dark:text-ochre",
  warning: "text-warning",
  success: "text-success",
  danger: "text-destructive",
  muted: "text-muted-foreground",
}

export const TONE_CHIP: Record<Tone, string> = {
  primary: "bg-primary/10 text-primary",
  ochre: "bg-ochre/15 text-ochre-strong dark:text-ochre",
  warning: "bg-warning/10 text-warning",
  success: "bg-success/10 text-success",
  danger: "bg-destructive/10 text-destructive",
  muted: "bg-muted text-muted-foreground",
}

export const TONE_DOT: Record<Tone, string> = {
  primary: "bg-primary",
  ochre: "bg-ochre",
  warning: "bg-warning",
  success: "bg-success",
  danger: "bg-destructive",
  muted: "bg-muted-foreground",
}

/** The application states of SA-13, in the order of the process. */
export const APPLICATION_STATES: {
  value: string
  label: string
  tone: Tone
  hint: string
}[] = [
  {
    value: "BROUILLON",
    label: "Brouillon",
    tone: "muted",
    hint: "Préinscription non envoyée",
  },
  {
    value: "PREINSCRIT",
    label: "Préinscrit",
    tone: "primary",
    hint: "QCM à passer",
  },
  {
    value: "QCM_TERMINE",
    label: "QCM terminé",
    tone: "primary",
    hint: "Recommandation à valider",
  },
  {
    value: "ORIENTATION_VALIDEE",
    label: "Orientation validée",
    tone: "primary",
    hint: "En attente de créneau",
  },
  {
    value: "ENTRETIEN_PLANIFIE",
    label: "Entretien planifié",
    tone: "ochre",
    hint: "Entretien à venir",
  },
  {
    value: "ENTRETIEN_REALISE",
    label: "Entretien réalisé",
    tone: "ochre",
    hint: "Décision à saisir",
  },
  {
    value: "COMPLEMENT_DEMANDE",
    label: "Complément demandé",
    tone: "warning",
    hint: "Pièce demandée",
  },
  {
    value: "ADMIS",
    label: "Admis",
    tone: "success",
    hint: "Inscription à confirmer",
  },
  {
    value: "REFUSE",
    label: "Refusé",
    tone: "danger",
    hint: "Décision notifiée",
  },
  { value: "INSCRIT", label: "Inscrit", tone: "success", hint: "Dossier clos" },
  {
    value: "ABANDONNE",
    label: "Abandonné",
    tone: "muted",
    hint: "Désistement",
  },
]

const FALLBACK = { label: "", tone: "muted" as Tone, hint: "" }

export function stateOf(value: string) {
  const found = APPLICATION_STATES.find((state) => state.value === value)
  return found ?? { ...FALLBACK, value, label: value }
}

/** States that still wait for something: their dot pulses. */
export const LIVE_STATES = new Set(["BROUILLON", "ENTRETIEN_PLANIFIE"])

export const CANDIDATE_STATES: Record<string, { label: string; tone: Tone }> = {
  VISITEUR: { label: "Visiteur", tone: "muted" },
  EN_PROFILAGE: { label: "En profilage", tone: "ochre" },
  ORIENTE: { label: "Orienté", tone: "primary" },
  ABANDONNE: { label: "Abandonné", tone: "muted" },
}

export const RECOMMENDATION_STATES: Record<string, string> = {
  proposed: "à valider",
  validated: "validée",
  adjusted: "ajustée",
}

export const APPOINTMENT_STATES: Record<string, { label: string; tone: Tone }> =
  {
    proposed: { label: "Proposé", tone: "ochre" },
    accepted: { label: "Accepté", tone: "success" },
    declined: { label: "Refusé par le candidat", tone: "muted" },
    cancelled: { label: "Annulé", tone: "muted" },
    done: { label: "Réalisé", tone: "primary" },
  }

export const RESULTS: Record<string, { label: string; tone: Tone }> = {
  admitted: { label: "Admis", tone: "success" },
  refused: { label: "Refusé", tone: "danger" },
  more_info: { label: "Complément demandé", tone: "warning" },
}

export const ACTORS: Record<string, string> = {
  candidate: "Candidat",
  academic_manager: "Responsable académique",
  interview_manager: "Responsable des entretiens",
  admin: "Administrateur",
  agent: "Assistant",
  system: "Système",
}

export const LANGUAGES: Record<string, string> = {
  fr: "Français",
  "ar-TN": "Arabe tunisien",
  arabizi: "Arabizi",
}

/** Field names of the pre-registration form (SA-74), as the API lists them. */
export const FIELDS: Record<string, string> = {
  first_name: "prénom",
  last_name: "nom",
  phone: "téléphone",
  birth_date: "date de naissance",
  city: "ville",
  bac_section: "section du bac",
  bac_average: "moyenne du bac",
  bac_year: "année du bac",
  program_id: "formation",
}

export function fullName(person: {
  first_name: string | null
  last_name: string | null
}): string | null {
  const name = [person.first_name, person.last_name].filter(Boolean).join(" ")
  return name || null
}

export function initials(name: string | null): string {
  if (!name) return "?"
  return name
    .split(" ")
    .map((word) => word[0])
    .join("")
    .slice(0, 2)
    .toUpperCase()
}

const DAY = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
})
const TIME = new Intl.DateTimeFormat("fr-FR", {
  hour: "2-digit",
  minute: "2-digit",
})
const SHORT = new Intl.DateTimeFormat("fr-FR", {
  weekday: "short",
  day: "2-digit",
  month: "short",
})
const LONG = new Intl.DateTimeFormat("fr-FR", {
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
})

export const formatDate = (value: string) => DAY.format(new Date(value))
export const formatTime = (value: string) => TIME.format(new Date(value))
export const formatShort = (value: string) => SHORT.format(new Date(value))
export const formatLong = (value: string) => LONG.format(new Date(value))

/** "Mer. 23 déc. · 10:00" */
export function appointmentWhen(appointment: Appointment): string {
  const day = formatShort(appointment.starts_at)
  return `${day.charAt(0).toUpperCase()}${day.slice(1)} · ${formatTime(appointment.starts_at)}`
}

/** "Il y a 2 h", "Hier", "Il y a 21 j" */
export function since(value: string): string {
  const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000)
  if (minutes < 60) return `Il y a ${Math.max(minutes, 1)} min`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `Il y a ${hours} h`
  const days = Math.round(hours / 24)
  return days === 1 ? "Hier" : `Il y a ${days} j`
}

/** Query string of the filters: empty values are left out. */
export function query(
  params: Record<string, string | number | boolean | null | undefined>
): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "")
      search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ""
}
