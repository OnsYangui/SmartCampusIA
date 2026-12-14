/** SA-93 / SA-94 — types and labels shared by the documents page and the dashboard. */

export type Category =
  | "reglement"
  | "fiche_formation"
  | "frais"
  | "calendrier"
  | "admission"
  | "faq"
  | "autre"

/** Same order and values as DOCUMENT_CATEGORIES in the backend (migration 0018). */
export const CATEGORIES: { value: Category; label: string }[] = [
  { value: "reglement", label: "Règlement" },
  { value: "fiche_formation", label: "Fiche formation" },
  { value: "frais", label: "Frais et tarifs" },
  { value: "calendrier", label: "Calendrier" },
  { value: "admission", label: "Admission" },
  { value: "faq", label: "FAQ" },
  { value: "autre", label: "Autre" },
]

export function categoryLabel(value: string): string {
  return CATEGORIES.find((c) => c.value === value)?.label ?? "Autre"
}

/** One run of the indexing (`last_sync` of a document, SA-94). */
export type Sync = {
  id: string
  document_version: number
  trigger_type: "upload" | "update" | "scheduled" | "model_change"
  status: "pending" | "running" | "succeeded" | "failed"
  embedding_model: string
  fragments_count: number | null
  error_message: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

/** Where a document stands in the vector store: its latest run, or never queued. */
export type IndexingState = Sync["status"] | "never"

export function indexingState(sync: Sync | null | undefined): IndexingState {
  return sync ? sync.status : "never"
}

export const INDEXING: Record<IndexingState, { label: string; tone: string }> =
  {
    succeeded: { label: "Indexé", tone: "bg-success/10 text-success" },
    running: { label: "En cours", tone: "bg-secondary text-primary" },
    pending: { label: "En attente", tone: "bg-warning/10 text-warning" },
    failed: { label: "Échec", tone: "bg-destructive/10 text-destructive" },
    never: { label: "Jamais traité", tone: "bg-muted text-foreground" },
  }

export const TRIGGERS: Record<Sync["trigger_type"], string> = {
  upload: "dépôt",
  update: "relance",
  scheduled: "collecte planifiée",
  model_change: "changement de modèle",
}

/** "il y a 3 min", "il y a 2 h", "il y a 4 j", then the date. */
export function timeAgo(value: string): string {
  const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000)
  if (minutes < 1) return "à l'instant"
  if (minutes < 60) return `il y a ${minutes} min`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `il y a ${hours} h`
  const days = Math.round(hours / 24)
  if (days < 8) return `il y a ${days} j`
  return new Date(value).toLocaleDateString("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  })
}
