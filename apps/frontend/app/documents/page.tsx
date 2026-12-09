"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { RequireRole } from "@/components/require-role"
import { DocumentDetail } from "@/components/document-detail"
import { StaffShell } from "@/components/staff-shell"
import { apiFetch, type User } from "@/lib/auth"
import {
  CATEGORIES,
  INDEXING,
  categoryLabel,
  indexingState,
  timeAgo,
  type Category,
  type IndexingState,
  type Sync,
} from "@/lib/documents"

type DocumentItem = {
  id: string
  institution_id: string
  program_id: string | null
  title: string
  category: Category
  source_type: string
  version: number
  status: "active" | "archived"
  created_at: string
  valid_until: string | null
  owner: string | null
  valid_from: string | null
  review_due: string | null
  review_state: "pending" | "approved" | "published" | "rejected"
  review_basis: "bulk" | "admin" | null
  published_version: number | null
  institution_confirmed_on: string | null
  last_sync: Sync | null
}

type Program = {
  id: string
  name: string
  institution: { id: string; code: string }
}
type Institution = { id: string; code: string; name: string }
type Tab = "active" | "archived"

/** A confirmation asked before an action (replaces window.confirm / window.prompt). */
type Pending = {
  title: string
  text: string
  confirmLabel: string
  danger?: boolean
  /** When set, the dialog asks for this text before confirming. */
  inputLabel?: string
  run: (input: string) => Promise<void>
}

const INPUT =
  "h-11 rounded-xl border border-input bg-card px-3.5 text-[15px] font-normal outline-none focus:border-ring focus:ring-4 focus:ring-ring/15"
const FILTER =
  "h-10 rounded-xl border border-input bg-card px-3 text-sm outline-none focus:border-ring focus:ring-4 focus:ring-ring/15"
const PAGE_SIZE = 10
const REFRESH_MS = 10_000

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json()
    if (typeof body?.message === "string") return body.message
  } catch {
    // pas de JSON : message par défaut ci-dessous
  }
  if (response.status === 403)
    return "Tu n'as pas le droit de faire cette action."
  return "Une erreur est survenue, réessaie."
}

async function fetchList<T>(path: string): Promise<T[]> {
  const response = await apiFetch(path)
  if (!response.ok) throw new Error(await readError(response))
  const data = await response.json()
  return data.items ?? []
}

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  })
}

/** Today as the API writes dates (YYYY-MM-DD), in UTC like the database. */
const today = () => new Date().toISOString().slice(0, 10)

const REVIEW = {
  pending: ["À valider", "bg-warning/10 text-warning"],
  approved: ["Approuvé, non publié", "bg-secondary text-primary"],
  published: ["Publié", "bg-success/10 text-success"],
  rejected: ["Rejeté", "bg-destructive/10 text-destructive"],
} as const

function Review({ doc }: { doc: DocumentItem }) {
  const [label, tone] = REVIEW[doc.review_state]
  return (
    <span className="flex flex-col items-start gap-1">
      <span
        data-testid="review-state"
        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
      >
        {label}
      </span>
      <span className="text-xs text-muted-foreground">
        {doc.institution_confirmed_on
          ? "Confirmé par l'établissement"
          : doc.review_basis === "bulk"
            ? "Chargé en lot, jamais relu"
            : "Non confirmé par l'établissement"}
        {doc.review_due && doc.review_due <= today() ? " · à revoir" : ""}
      </span>
    </span>
  )
}

/** SA-94 — the latest indexing run of a document, with its error if it failed. */
function Indexing({ sync }: { sync: Sync | null }) {
  const state = indexingState(sync)
  const { label, tone } = INDEXING[state]
  let detail = "Pas encore mis dans la file"
  if (sync?.status === "succeeded")
    detail = `${sync.fragments_count ?? 0} fragments · ${timeAgo(sync.finished_at ?? sync.created_at)}`
  if (sync?.status === "running")
    detail = `Démarré ${timeAgo(sync.started_at ?? sync.created_at)}`
  if (sync?.status === "pending")
    detail = sync.error_message
      ? `${sync.error_message}, nouvel essai automatique`
      : "Dans la file d'attente"
  if (sync?.status === "failed")
    detail = sync.error_message ?? "Erreur inconnue"
  return (
    <span className="flex flex-col items-start gap-1">
      <span
        data-testid="indexing-state"
        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
      >
        <span
          className={`size-1.5 rounded-full bg-current ${state === "running" ? "animate-pulse" : ""}`}
        />
        {label}
        {sync && state !== "succeeded" ? ` · v${sync.document_version}` : ""}
      </span>
      <span
        className={`text-xs ${state === "failed" ? "text-destructive" : "text-muted-foreground"}`}
      >
        {detail}
      </span>
    </span>
  )
}

function Version({ doc }: { doc: DocumentItem }) {
  return (
    <span className="flex flex-col gap-0.5">
      <span className="font-heading text-base font-semibold">
        v{doc.version}
      </span>
      <span className="text-xs text-muted-foreground">
        {doc.published_version === null
          ? "Pas encore en ligne"
          : doc.published_version !== doc.version
            ? `En ligne : v${doc.published_version}`
            : "En ligne"}
      </span>
    </span>
  )
}

function Modal({
  title,
  subtitle,
  onClose,
  children,
}: {
  title: string
  subtitle: string
  onClose: () => void
  children: React.ReactNode
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-deep/60 p-4">
      <div
        role="dialog"
        aria-label={title}
        className="flex max-h-[90svh] w-full max-w-lg flex-col gap-5 overflow-y-auto rounded-3xl bg-card p-7 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-foreground">{title}</h2>
            <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
          </div>
          <button
            type="button"
            aria-label="Fermer"
            onClick={onClose}
            className="size-9 shrink-0 rounded-lg bg-muted text-muted-foreground hover:bg-accent"
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

function Buttons({
  busy,
  label,
  busyLabel,
  onClose,
  danger = false,
}: {
  busy: boolean
  label: string
  busyLabel: string
  onClose: () => void
  danger?: boolean
}) {
  return (
    <div className="flex justify-end gap-3">
      <button
        type="button"
        onClick={onClose}
        className="h-11 rounded-xl border border-input px-5 text-sm font-semibold hover:bg-muted"
      >
        Annuler
      </button>
      <button
        type="submit"
        disabled={busy}
        className={`h-11 rounded-xl px-6 text-sm font-semibold disabled:opacity-60 ${
          danger
            ? "bg-destructive text-white hover:bg-destructive/85"
            : "bg-primary text-primary-foreground hover:bg-primary/85"
        }`}
      >
        {busy ? busyLabel : label}
      </button>
    </div>
  )
}

function ProgramSelect({
  value,
  onChange,
  programs,
}: {
  value: string
  onChange: (value: string) => void
  programs: Program[]
}) {
  return (
    <label className="flex flex-col gap-1.5 text-sm font-semibold">
      <span>
        Formation concernée{" "}
        <span className="font-normal text-muted-foreground">(facultatif)</span>
      </span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={INPUT}
      >
        <option value="">Tout l&apos;établissement</option>
        {programs.map((program) => (
          <option key={program.id} value={program.id}>
            {program.name}
          </option>
        ))}
      </select>
    </label>
  )
}

function CategorySelect({
  value,
  onChange,
}: {
  value: Category
  onChange: (value: Category) => void
}) {
  return (
    <label className="flex flex-col gap-1.5 text-sm font-semibold">
      Catégorie
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as Category)}
        className={INPUT}
      >
        {CATEGORIES.map((category) => (
          <option key={category.value} value={category.value}>
            {category.label}
          </option>
        ))}
      </select>
    </label>
  )
}

function ErrorLine({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p
      role="alert"
      className="rounded-xl bg-destructive/5 px-3.5 py-2.5 text-sm text-destructive"
    >
      {message}
    </p>
  )
}

function ConfirmModal({
  pending,
  onClose,
}: {
  pending: Pending
  onClose: () => void
}) {
  const [input, setInput] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (pending.inputLabel && !input.trim()) {
      setError("Ce champ est obligatoire.")
      return
    }
    setBusy(true)
    setError(null)
    try {
      await pending.run(input.trim())
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : "Une erreur est survenue.")
      setBusy(false)
    }
  }

  return (
    <Modal title={pending.title} subtitle={pending.text} onClose={onClose}>
      <form onSubmit={submit} className="flex flex-col gap-5">
        {pending.inputLabel && (
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            {pending.inputLabel}
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              maxLength={120}
              autoFocus
              className={INPUT}
            />
          </label>
        )}
        <ErrorLine message={error} />
        <Buttons
          busy={busy}
          label={pending.confirmLabel}
          busyLabel="Patiente…"
          onClose={onClose}
          danger={pending.danger}
        />
      </form>
    </Modal>
  )
}

function AddModal({
  user,
  programs,
  institutions,
  onClose,
  onDone,
}: {
  user: User
  programs: Program[]
  institutions: Institution[]
  onClose: () => void
  onDone: () => void
}) {
  const isAdmin = user.role === "admin"
  const [title, setTitle] = useState("")
  const [category, setCategory] = useState<Category>("autre")
  const [file, setFile] = useState<File | null>(null)
  const [institutionId, setInstitutionId] = useState("")
  const [programId, setProgramId] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const scope = isAdmin ? institutionId : user.institution_id
  const options = programs.filter((p) => p.institution.id === scope)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!file) {
      setError("Choisis un fichier PDF.")
      return
    }
    if (isAdmin && !institutionId) {
      setError("Choisis l'établissement.")
      return
    }
    setBusy(true)
    setError(null)
    const body = new FormData()
    body.append("title", title.trim())
    body.append("category", category)
    body.append("file", file)
    if (isAdmin) body.append("institution_id", institutionId)
    if (programId) body.append("program_id", programId)
    const response = await apiFetch("/documents", { method: "POST", body })
    setBusy(false)
    if (!response.ok) {
      setError(await readError(response))
      return
    }
    onDone()
  }

  return (
    <Modal
      title="Importer un document"
      subtitle="Le fichier est conservé puis indexé pour que l'assistant puisse s'en servir."
      onClose={onClose}
    >
      <form onSubmit={submit} className="flex flex-col gap-5">
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          Titre
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
            maxLength={200}
            className={INPUT}
          />
        </label>

        <CategorySelect value={category} onChange={setCategory} />

        {isAdmin && (
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            Établissement
            <select
              value={institutionId}
              onChange={(e) => {
                setInstitutionId(e.target.value)
                setProgramId("")
              }}
              className={INPUT}
            >
              <option value="">Choisir…</option>
              {institutions.map((institution) => (
                <option key={institution.id} value={institution.id}>
                  {institution.code} · {institution.name}
                </option>
              ))}
            </select>
          </label>
        )}

        <ProgramSelect
          value={programId}
          onChange={setProgramId}
          programs={options}
        />

        <label className="flex cursor-pointer items-center gap-4 rounded-2xl border-2 border-dashed border-primary/40 bg-secondary p-4">
          <span className="flex size-12 shrink-0 items-center justify-center rounded-xl border border-primary/30 bg-card text-xs font-bold text-primary">
            PDF
          </span>
          <span className="flex min-w-0 flex-col">
            <span className="truncate text-sm font-semibold">
              {file ? file.name : "Choisir un fichier PDF"}
            </span>
            <span className="text-xs text-muted-foreground">
              PDF uniquement, 20 Mo maximum
            </span>
          </span>
          <input
            type="file"
            accept="application/pdf"
            className="sr-only"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </label>

        <ErrorLine message={error} />
        <Buttons
          busy={busy}
          label="Envoyer le document"
          busyLabel="Envoi…"
          onClose={onClose}
        />
      </form>
    </Modal>
  )
}

function EditModal({
  document,
  programs,
  onClose,
  onDone,
}: {
  document: DocumentItem
  programs: Program[]
  onClose: () => void
  onDone: () => void
}) {
  const [title, setTitle] = useState(document.title)
  const [category, setCategory] = useState<Category>(document.category)
  const [programId, setProgramId] = useState(document.program_id ?? "")
  const [validUntil, setValidUntil] = useState(document.valid_until ?? "")
  const [owner, setOwner] = useState(document.owner ?? "")
  const [validFrom, setValidFrom] = useState(document.valid_from ?? "")
  const [reviewDue, setReviewDue] = useState(document.review_due ?? "")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const options = programs.filter(
    (p) => p.institution.id === document.institution_id
  )

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    const response = await apiFetch(`/documents/${document.id}`, {
      method: "PUT",
      body: JSON.stringify({
        title: title.trim(),
        category,
        program_id: programId || null,
        valid_until: validUntil || null,
        valid_from: validFrom || null,
        review_due: reviewDue || null,
        owner: owner.trim() || null,
      }),
    })
    setBusy(false)
    if (!response.ok) {
      setError(await readError(response))
      return
    }
    onDone()
  }

  return (
    <Modal
      title="Modifier le document"
      subtitle="Titre, catégorie, formation concernée, validité et responsable."
      onClose={onClose}
    >
      <form onSubmit={submit} className="flex flex-col gap-5">
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          Titre
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
            maxLength={200}
            className={INPUT}
          />
        </label>
        <CategorySelect value={category} onChange={setCategory} />
        <ProgramSelect
          value={programId}
          onChange={setProgramId}
          programs={options}
        />
        <div className="grid gap-5 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            Valable jusqu&apos;au
            <input
              type="date"
              value={validUntil}
              onChange={(e) => setValidUntil(e.target.value)}
              className={INPUT}
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            Valable à partir du
            <input
              type="date"
              value={validFrom}
              onChange={(e) => setValidFrom(e.target.value)}
              className={INPUT}
            />
          </label>
        </div>

        <p className="-mt-3 text-xs text-muted-foreground">
          Dates facultatives. Après la date de fin, l&apos;assistant
          n&apos;utilise plus le document.
        </p>
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          À revoir le (facultatif)
          <input
            type="date"
            value={reviewDue}
            onChange={(e) => setReviewDue(e.target.value)}
            className={INPUT}
          />
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          Service responsable (facultatif)
          <input
            value={owner}
            onChange={(e) => setOwner(e.target.value)}
            maxLength={120}
            className={INPUT}
          />
        </label>
        <ErrorLine message={error} />
        <Buttons
          busy={busy}
          label="Enregistrer"
          busyLabel="Enregistrement…"
          onClose={onClose}
        />
      </form>
    </Modal>
  )
}

function DocumentsContent({ user }: { user: User }) {
  const [tab, setTab] = useState<Tab>("active")
  const [active, setActive] = useState<DocumentItem[]>([])
  const [archived, setArchived] = useState<DocumentItem[]>([])
  const [programs, setPrograms] = useState<Program[]>([])
  const [institutions, setInstitutions] = useState<Institution[]>([])
  const [search, setSearch] = useState("")
  const [category, setCategory] = useState<Category | "">("")
  const [indexing, setIndexing] = useState<IndexingState | "">("")
  const [page, setPage] = useState(1)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<DocumentItem | null>(null)
  const [pending, setPending] = useState<Pending | null>(null)
  const [menuId, setMenuId] = useState<string | null>(null)
  const [detailId, setDetailId] = useState<string | null>(null)
  const versionInput = useRef<HTMLInputElement>(null)
  const versionTarget = useRef<string | null>(null)
  // Pour recharger la liste, on change ce compteur : l'effet ci-dessous se relance.
  const [refresh, setRefresh] = useState(0)
  const reload = useCallback(() => setRefresh((n) => n + 1), [])

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const [a, b] = await Promise.all([
          fetchList<DocumentItem>("/documents?status=active&size=100"),
          fetchList<DocumentItem>("/documents?status=archived&size=100"),
        ])
        if (cancelled) return
        setActive(a)
        setArchived(b)
        setError(null)
      } catch (e) {
        if (!cancelled) {
          setError(
            e instanceof Error
              ? e.message
              : "Impossible de charger les documents."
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
  }, [refresh])

  // SA-94 : tant qu'un traitement est en attente ou en cours, on rafraîchit la liste.
  const working = active.some((d) =>
    ["pending", "running"].includes(indexingState(d.last_sync))
  )
  useEffect(() => {
    if (!working) return
    const timer = window.setInterval(reload, REFRESH_MS)
    return () => window.clearInterval(timer)
  }, [working, reload])

  useEffect(() => {
    void fetchList<Program>("/programs?size=100")
      .then(setPrograms)
      .catch(() => setPrograms([]))
    if (user.role === "admin") {
      void fetchList<Institution>("/institutions?size=100")
        .then(setInstitutions)
        .catch(() => setInstitutions([]))
    }
  }, [user.role])

  const programName = useMemo(
    () => new Map(programs.map((p) => [p.id, p.name])),
    [programs]
  )
  const published = active.filter((d) => d.published_version !== null).length
  const waiting = active.filter((d) => d.review_state !== "published").length
  const failed = active.filter(
    (d) => indexingState(d.last_sync) === "failed"
  ).length

  const rows = useMemo(() => {
    const list = tab === "active" ? active : archived
    const term = search.trim().toLowerCase()
    return list.filter(
      (d) =>
        (!term || d.title.toLowerCase().includes(term)) &&
        (!category || d.category === category) &&
        (!indexing || indexingState(d.last_sync) === indexing)
    )
  }, [tab, active, archived, search, category, indexing])

  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE))
  const current = Math.min(page, pages)
  const shown = rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE)

  async function send(path: string, init: RequestInit): Promise<void> {
    const response = await apiFetch(path, init)
    if (!response.ok) throw new Error(await readError(response))
    setError(null)
    reload()
  }

  function askArchive(doc: DocumentItem) {
    setMenuId(null)
    setPending({
      title: "Retirer ce document ?",
      text: `L'assistant n'utilisera plus « ${doc.title} ». Il reste consultable dans l'onglet Archivés, il n'est jamais supprimé.`,
      confirmLabel: "Retirer",
      danger: true,
      run: () => send(`/documents/${doc.id}`, { method: "DELETE" }),
    })
  }

  function askRetry(doc: DocumentItem) {
    setMenuId(null)
    setPending({
      title: "Relancer l'indexation ?",
      text: `« ${doc.title} » sera remis dans la file. La version en ligne, s'il y en a une, reste utilisée jusqu'à la fin du traitement. Dernière erreur : ${doc.last_sync?.error_message ?? "inconnue"}.`,
      confirmLabel: "Relancer",
      run: () => send(`/documents/${doc.id}/reindex`, { method: "POST" }),
    })
  }

  function review(doc: DocumentItem, action: string) {
    setMenuId(null)
    const post = (body: Record<string, string>) =>
      send(`/documents/${doc.id}/review`, {
        method: "POST",
        body: JSON.stringify(body),
      })
    if (action === "confirm") {
      setPending({
        title: "Confirmation de l'établissement",
        text: `Qui a confirmé le contenu de « ${doc.title} » au nom de l'établissement ?`,
        confirmLabel: "Enregistrer",
        inputLabel: "Nom et fonction",
        run: (name) => post({ action, confirmed_by: name }),
      })
      return
    }
    void post({ action }).catch((e: Error) => setError(e.message))
  }

  async function sendVersion(file: File) {
    const id = versionTarget.current
    if (!id) return
    const body = new FormData()
    body.append("file", file)
    await send(`/documents/${id}/versions`, { method: "POST", body }).catch(
      (e: Error) => setError(e.message)
    )
  }

  return (
    <StaffShell
      title="Documents officiels"
      description="Les sources sur lesquelles l'assistant s'appuie pour répondre aux candidats, avec leur catégorie, leur version et leur état d'indexation."
      actions={
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="h-11 rounded-xl bg-primary px-5 text-sm font-semibold text-primary-foreground hover:bg-primary/85"
        >
          + Importer un document
        </button>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            value: active.length,
            label: "Documents actifs",
            tone: "bg-secondary text-primary",
          },
          {
            value: published,
            label: "Publiés, utilisables par l'assistant",
            tone: "bg-success/10 text-success",
          },
          {
            value: waiting,
            label: "À valider ou rejetés",
            tone: "bg-warning/10 text-warning",
          },
          {
            value: failed,
            label: "Indexation en échec, à relancer",
            tone: "bg-destructive/10 text-destructive",
          },
        ].map((card) => (
          <div
            key={card.label}
            className="flex items-center gap-4 rounded-2xl border border-border bg-card px-5 py-4"
          >
            <span
              className={`flex size-11 shrink-0 items-center justify-center rounded-xl text-xl font-bold ${card.tone}`}
            >
              {card.value}
            </span>
            <span className="text-sm text-muted-foreground">{card.label}</span>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-1 flex-wrap items-center gap-2.5">
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setPage(1)
            }}
            placeholder="Rechercher un document…"
            aria-label="Rechercher un document"
            className={`${FILTER} w-full max-w-xs`}
          />
          <select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value as Category | "")
              setPage(1)
            }}
            aria-label="Filtrer par catégorie"
            className={FILTER}
          >
            <option value="">Toutes les catégories</option>
            {CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
          <select
            value={indexing}
            onChange={(e) => {
              setIndexing(e.target.value as IndexingState | "")
              setPage(1)
            }}
            aria-label="Filtrer par état d'indexation"
            className={FILTER}
          >
            <option value="">Tous les états d&apos;indexation</option>
            {(Object.keys(INDEXING) as IndexingState[]).map((state) => (
              <option key={state} value={state}>
                {INDEXING[state].label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex gap-1.5 rounded-xl bg-muted p-1">
          {(["active", "archived"] as const).map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => {
                setTab(value)
                setPage(1)
              }}
              className={`h-8 rounded-lg px-4 text-sm ${
                tab === value
                  ? "bg-card font-semibold shadow-sm"
                  : "text-muted-foreground"
              }`}
            >
              {value === "active"
                ? `Actifs · ${active.length}`
                : `Archivés · ${archived.length}`}
            </button>
          ))}
        </div>
      </div>

      <ErrorLine message={error} />

      <div className="rounded-2xl border border-border bg-card shadow-sm">
        <div className="hidden grid-cols-[minmax(0,3fr)_minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,2fr)_minmax(0,1.8fr)_11rem] gap-4 rounded-t-2xl border-b border-border bg-muted px-5 py-3 text-xs font-semibold tracking-wide text-muted-foreground uppercase lg:grid">
          <span>Document</span>
          <span>Catégorie</span>
          <span>Version</span>
          <span>Indexation</span>
          <span>Validation</span>
          <span className="text-right">Actions</span>
        </div>

        {loading && (
          <p className="px-5 py-8 text-sm text-muted-foreground">Chargement…</p>
        )}
        {!loading && shown.length === 0 && (
          <p className="px-5 py-8 text-sm text-muted-foreground">
            Aucun document.
          </p>
        )}

        {shown.map((doc) => {
          const state = indexingState(doc.last_sync)
          const canRetry = doc.status === "active" && state === "failed"
          return (
            <div
              key={doc.id}
              className={`grid grid-cols-1 items-center gap-3 border-b border-border px-5 py-3.5 text-sm last:border-b-0 lg:grid-cols-[minmax(0,3fr)_minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,2fr)_minmax(0,1.8fr)_11rem] lg:gap-4 ${
                canRetry ? "bg-destructive/[0.03]" : ""
              }`}
            >
              <span className="flex items-center gap-3 font-semibold">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-secondary text-[11px] font-bold text-primary">
                  {doc.source_type === "web_page" ? "WEB" : "PDF"}
                </span>
                <span className="flex min-w-0 flex-col gap-0.5">
                  <button
                    type="button"
                    onClick={() => setDetailId(doc.id)}
                    className="text-left hover:text-primary hover:underline"
                  >
                    {doc.title}
                  </button>
                  <span className="text-xs font-normal text-muted-foreground">
                    {doc.program_id
                      ? (programName.get(doc.program_id) ?? "Formation précise")
                      : "Tout l'établissement"}
                    {doc.owner ? ` · ${doc.owner}` : ""} · ajouté le{" "}
                    {formatDate(doc.created_at)}
                  </span>
                </span>
              </span>
              <span>
                <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-semibold text-primary">
                  {categoryLabel(doc.category)}
                </span>
              </span>
              <Version doc={doc} />
              <Indexing sync={doc.last_sync} />
              <span>
                {doc.status === "archived" ? (
                  <span className="rounded-full bg-muted px-2.5 py-1 text-xs font-semibold text-foreground">
                    Retiré
                  </span>
                ) : doc.valid_until && doc.valid_until < today() ? (
                  <span className="rounded-full bg-destructive/10 px-2.5 py-1 text-xs font-semibold text-destructive">
                    Expiré
                  </span>
                ) : doc.version === 0 ? (
                  <span className="text-xs text-muted-foreground">
                    Après l&apos;indexation
                  </span>
                ) : (
                  <Review doc={doc} />
                )}
              </span>
              <span className="relative flex items-center justify-end gap-2">
                {doc.status === "active" && (
                  <>
                    {canRetry ? (
                      <button
                        type="button"
                        onClick={() => askRetry(doc)}
                        className="h-8 rounded-lg bg-primary px-3 text-[13px] font-semibold whitespace-nowrap text-primary-foreground hover:bg-primary/85"
                      >
                        ↻ Relancer
                      </button>
                    ) : (
                      doc.source_type !== "web_page" && (
                        <button
                          type="button"
                          onClick={() => {
                            versionTarget.current = doc.id
                            versionInput.current?.click()
                          }}
                          className="h-8 rounded-lg bg-secondary px-3 text-[13px] font-semibold whitespace-nowrap text-secondary-foreground hover:bg-accent"
                        >
                          Nouvelle version
                        </button>
                      )
                    )}
                    <button
                      type="button"
                      aria-label="Plus d'actions"
                      onClick={() =>
                        setMenuId(menuId === doc.id ? null : doc.id)
                      }
                      className="size-8 rounded-lg border border-input text-muted-foreground hover:bg-muted"
                    >
                      ⋯
                    </button>
                    {menuId === doc.id && (
                      <div className="absolute top-10 right-0 z-10 flex w-52 flex-col overflow-hidden rounded-xl border border-border bg-card shadow-xl">
                        <button
                          type="button"
                          onClick={() => {
                            setMenuId(null)
                            setDetailId(doc.id)
                          }}
                          className="px-4 py-2.5 text-left text-sm hover:bg-muted"
                        >
                          Détail et historique
                        </button>
                        {canRetry && (
                          <button
                            type="button"
                            onClick={() => askRetry(doc)}
                            className="px-4 py-2.5 text-left text-sm font-semibold text-primary hover:bg-muted"
                          >
                            Relancer l&apos;indexation
                          </button>
                        )}
                        {canRetry && doc.source_type !== "web_page" && (
                          <button
                            type="button"
                            onClick={() => {
                              setMenuId(null)
                              versionTarget.current = doc.id
                              versionInput.current?.click()
                            }}
                            className="px-4 py-2.5 text-left text-sm hover:bg-muted"
                          >
                            Nouvelle version
                          </button>
                        )}
                        {doc.version > 0 && (
                          <>
                            <a
                              href={`/api/v1/documents/${doc.id}/file`}
                              target="_blank"
                              rel="noreferrer"
                              className="px-4 py-2.5 text-left text-sm hover:bg-muted"
                            >
                              Lire le contenu
                            </a>
                            {(
                              [
                                [
                                  "approve",
                                  "Approuver",
                                  doc.review_state !== "approved" &&
                                    !(
                                      doc.review_state === "published" &&
                                      doc.review_basis === "admin"
                                    ),
                                ],
                                [
                                  "publish",
                                  "Publier",
                                  doc.review_state === "approved",
                                ],
                                [
                                  "reject",
                                  "Rejeter",
                                  doc.review_state !== "rejected",
                                ],
                                ["confirm", "Confirmation reçue", true],
                              ] as const
                            )
                              .filter(([, , visible]) => visible)
                              .map(([action, label]) => (
                                <button
                                  key={action}
                                  type="button"
                                  onClick={() => review(doc, action)}
                                  className="px-4 py-2.5 text-left text-sm hover:bg-muted"
                                >
                                  {label}
                                </button>
                              ))}
                          </>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setMenuId(null)
                            setEditing(doc)
                          }}
                          className="px-4 py-2.5 text-left text-sm hover:bg-muted"
                        >
                          Modifier
                        </button>
                        <button
                          type="button"
                          onClick={() => askArchive(doc)}
                          className="px-4 py-2.5 text-left text-sm text-destructive hover:bg-destructive/5"
                        >
                          Retirer
                        </button>
                      </div>
                    )}
                  </>
                )}
              </span>
            </div>
          )
        })}

        {rows.length > PAGE_SIZE && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-5 py-3 text-sm text-muted-foreground">
            <span>
              {(current - 1) * PAGE_SIZE + 1}–
              {Math.min(current * PAGE_SIZE, rows.length)} sur {rows.length}{" "}
              documents
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={current === 1}
                onClick={() => setPage(current - 1)}
                className="h-8 rounded-lg border border-input px-3 font-semibold hover:bg-muted disabled:opacity-50"
              >
                Précédent
              </button>
              <button
                type="button"
                disabled={current === pages}
                onClick={() => setPage(current + 1)}
                className="h-8 rounded-lg border border-input px-3 font-semibold hover:bg-muted disabled:opacity-50"
              >
                Suivant
              </button>
            </div>
          </div>
        )}
      </div>

      <input
        ref={versionInput}
        type="file"
        accept="application/pdf"
        className="sr-only"
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = ""
          if (file) void sendVersion(file)
        }}
      />

      {adding && (
        <AddModal
          user={user}
          programs={programs}
          institutions={institutions}
          onClose={() => setAdding(false)}
          onDone={() => {
            setAdding(false)
            reload()
          }}
        />
      )}
      {editing && (
        <EditModal
          document={editing}
          programs={programs}
          onClose={() => setEditing(null)}
          onDone={() => {
            setEditing(null)
            reload()
          }}
        />
      )}
      {detailId && (
        <DocumentDetail
          documentId={detailId}
          refresh={refresh}
          onClose={() => setDetailId(null)}
          onRetry={(id) => {
            const doc = active.find((d) => d.id === id)
            if (doc) askRetry(doc)
          }}
          onEdit={(id) => {
            const doc = active.find((d) => d.id === id)
            if (doc) setEditing(doc)
          }}
          onArchive={(id) => {
            const doc = active.find((d) => d.id === id)
            if (doc) askArchive(doc)
          }}
        />
      )}
      {pending && (
        <ConfirmModal pending={pending} onClose={() => setPending(null)} />
      )}
    </StaffShell>
  )
}

function DocumentsGate() {
  const { user } = useAuth()
  if (!user) return null
  return <DocumentsContent user={user} />
}

export default function DocumentsPage() {
  // SA-5 : les documents sont réservés aux responsables académiques (leur établissement) et à l'admin.
  return (
    <RequireRole roles={["academic_manager", "admin"]}>
      <DocumentsGate />
    </RequireRole>
  )
}
