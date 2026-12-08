"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { RequireRole } from "@/components/require-role"
import { StaffShell } from "@/components/staff-shell"
import { apiFetch, type User } from "@/lib/auth"

type DocumentItem = {
  id: string
  institution_id: string
  program_id: string | null
  title: string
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
}

type Program = {
  id: string
  name: string
  institution: { id: string; code: string }
}
type Institution = { id: string; code: string; name: string }
type Tab = "active" | "archived"

const INPUT =
  "h-11 rounded-xl border border-input bg-card px-3.5 text-[15px] font-normal outline-none focus:border-ring focus:ring-4 focus:ring-ring/15"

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

function Status({ version }: { version: number }) {
  if (version > 0) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-success/10 px-2.5 py-1 text-xs font-semibold text-success">
        <span className="size-1.5 rounded-full bg-success" />
        Version {version} indexée
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-warning/10 px-2.5 py-1 text-xs font-semibold text-warning">
      <span className="size-1.5 rounded-full bg-warning" />
      En attente d&apos;indexation
    </span>
  )
}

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
        {doc.published_version && doc.published_version !== doc.version
          ? `En ligne : version ${doc.published_version} · `
          : ""}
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
        className="flex w-full max-w-lg flex-col gap-5 rounded-3xl bg-card p-7 shadow-2xl"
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
}: {
  busy: boolean
  label: string
  busyLabel: string
  onClose: () => void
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
        className="h-11 rounded-xl bg-primary px-6 text-sm font-semibold text-primary-foreground hover:bg-primary/85 disabled:opacity-60"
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
      title="Ajouter un document"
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
      subtitle="Titre, formation concernée, validité et responsable."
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
        <ProgramSelect
          value={programId}
          onChange={setProgramId}
          programs={options}
        />
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          Valable jusqu&apos;au (facultatif)
          <input
            type="date"
            value={validUntil}
            onChange={(e) => setValidUntil(e.target.value)}
            className={INPUT}
          />
          <span className="font-normal text-muted-foreground">
            Après cette date, l&apos;assistant n&apos;utilise plus le document.
          </span>
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-semibold">
          Valable à partir du (facultatif)
          <input
            type="date"
            value={validFrom}
            onChange={(e) => setValidFrom(e.target.value)}
            className={INPUT}
          />
        </label>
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
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<DocumentItem | null>(null)
  const [menuId, setMenuId] = useState<string | null>(null)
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

  const rows = useMemo(() => {
    const list = tab === "active" ? active : archived
    const term = search.trim().toLowerCase()
    return term
      ? list.filter((d) => d.title.toLowerCase().includes(term))
      : list
  }, [tab, active, archived, search])

  async function archive(doc: DocumentItem) {
    setMenuId(null)
    if (
      !window.confirm(
        `Retirer « ${doc.title} » ? L'assistant ne l'utilisera plus.`
      )
    )
      return
    const response = await apiFetch(`/documents/${doc.id}`, {
      method: "DELETE",
    })
    if (!response.ok) {
      setError(await readError(response))
      return
    }
    reload()
  }

  async function review(doc: DocumentItem, action: string) {
    setMenuId(null)
    const body: Record<string, string> = { action }
    if (action === "confirm") {
      const name = window.prompt(
        "Qui a confirmé ce contenu au nom de l'établissement ?"
      )
      if (!name?.trim()) return
      body.confirmed_by = name.trim()
    }
    const response = await apiFetch(`/documents/${doc.id}/review`, {
      method: "POST",
      body: JSON.stringify(body),
    })
    if (!response.ok) {
      setError(await readError(response))
      return
    }
    setError(null)
    await reload()
  }

  async function sendVersion(file: File) {
    const id = versionTarget.current
    if (!id) return
    const body = new FormData()
    body.append("file", file)
    const response = await apiFetch(`/documents/${id}/versions`, {
      method: "POST",
      body,
    })
    if (!response.ok) {
      setError(await readError(response))
      return
    }
    setError(null)
    reload()
  }

  return (
    <StaffShell
      title="Documents officiels"
      description="Les sources sur lesquelles l'assistant s'appuie pour répondre aux candidats, avec leur référence."
      actions={
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="h-11 rounded-xl bg-primary px-5 text-sm font-semibold text-primary-foreground hover:bg-primary/85"
        >
          + Ajouter un document
        </button>
      }
    >
      <div className="grid gap-4 sm:grid-cols-3">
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
            label: "En attente de validation ou rejetés",
            tone: "bg-warning/10 text-warning",
          },
        ].map((card) => (
          <div
            key={card.label}
            className="flex items-center gap-4 rounded-2xl border border-border bg-card px-5 py-4"
          >
            <span
              className={`flex size-11 items-center justify-center rounded-xl text-xl font-bold ${card.tone}`}
            >
              {card.value}
            </span>
            <span className="text-sm text-muted-foreground">{card.label}</span>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Rechercher un document…"
          aria-label="Rechercher un document"
          className="h-10 w-full max-w-sm rounded-xl border border-input bg-card px-3.5 text-sm outline-none focus:border-ring focus:ring-4 focus:ring-ring/15"
        />
        <div className="flex gap-1.5 rounded-xl bg-muted p-1">
          {(["active", "archived"] as const).map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setTab(value)}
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
        <div className="hidden grid-cols-[3fr_2fr_2fr_1.2fr_1.8fr] gap-4 rounded-t-2xl border-b border-border bg-muted px-5 py-3 text-xs font-semibold tracking-wide text-muted-foreground uppercase md:grid">
          <span>Document</span>
          <span>Formation</span>
          <span>Validation</span>
          <span>Ajouté le</span>
          <span className="text-right">Actions</span>
        </div>

        {loading && (
          <p className="px-5 py-8 text-sm text-muted-foreground">Chargement…</p>
        )}
        {!loading && rows.length === 0 && (
          <p className="px-5 py-8 text-sm text-muted-foreground">
            Aucun document.
          </p>
        )}

        {rows.map((doc) => (
          <div
            key={doc.id}
            className="grid grid-cols-1 items-center gap-3 border-b border-border px-5 py-3.5 text-sm last:border-b-0 md:grid-cols-[3fr_2fr_2fr_1.2fr_1.8fr] md:gap-4"
          >
            <span className="flex items-center gap-3 font-semibold">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-secondary text-[11px] font-bold text-primary">
                {doc.source_type === "web_page" ? "WEB" : "PDF"}
              </span>
              {doc.title}
            </span>
            <span className="text-muted-foreground">
              {doc.program_id
                ? (programName.get(doc.program_id) ?? "Formation précise")
                : "Tout l'établissement"}
            </span>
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
                <Status version={doc.version} />
              ) : (
                <Review doc={doc} />
              )}
            </span>
            <span className="text-muted-foreground">
              {formatDate(doc.created_at)}
            </span>
            <span className="relative flex items-center justify-end gap-2">
              {doc.status === "active" && (
                <>
                  {doc.source_type !== "web_page" && (
                    <button
                      type="button"
                      onClick={() => {
                        versionTarget.current = doc.id
                        versionInput.current?.click()
                      }}
                      className="h-8 rounded-lg bg-secondary px-3 text-[13px] font-semibold text-secondary-foreground hover:bg-accent"
                    >
                      Nouvelle version
                    </button>
                  )}
                  <button
                    type="button"
                    aria-label="Plus d'actions"
                    onClick={() => setMenuId(menuId === doc.id ? null : doc.id)}
                    className="size-8 rounded-lg border border-input text-muted-foreground hover:bg-muted"
                  >
                    ⋯
                  </button>
                  {menuId === doc.id && (
                    <div className="absolute top-10 right-0 z-10 flex w-44 flex-col overflow-hidden rounded-xl border border-border bg-card shadow-xl">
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
                            .filter(([, , shown]) => shown)
                            .map(([action, label]) => (
                              <button
                                key={action}
                                type="button"
                                onClick={() => void review(doc, action)}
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
                        onClick={() => void archive(doc)}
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
        ))}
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
