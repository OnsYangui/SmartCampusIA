"use client"

import { ChevronRight, Info, Plus, Search } from "lucide-react"
import Link from "next/link"
import { useEffect, useMemo, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { ProgramForm } from "@/components/catalog/program-form"
import {
  Confirm,
  ErrorLine,
  Kpi,
  PRIMARY,
  Publication,
  SMALL,
  Segmented,
  TD,
  TH,
} from "@/components/catalog/ui"
import { RequireRole } from "@/components/require-role"
import { StaffShell } from "@/components/staff-shell"
import type { User } from "@/lib/auth"
import {
  MANAGE,
  PROGRAM_TYPES,
  getJson,
  isOffered,
  send,
  typeLabel,
  type Fee,
  type Institution,
  type Program,
  type Requirements,
  type Status,
} from "@/lib/catalog-admin"
import { cn } from "@/lib/utils"

type Row = { program: Program; requirements: Requirements; fees: Fee[] }
type Tab = "all" | Status
type Pending = {
  title: string
  text: string
  label: string
  danger?: boolean
  run: () => Promise<void>
}

const FILTER =
  "h-10 rounded-xl border border-input bg-card px-3 text-sm outline-none focus:border-ring focus:ring-4 focus:ring-ring/15"
const CHIP = "rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap"
const OK = "bg-success/10 text-success"
const WAIT = "bg-warning/10 text-warning"
const NONE = "bg-muted text-foreground"

async function loadRow(program: Program): Promise<Row> {
  const [requirements, fees] = await Promise.all([
    getJson<Requirements>(
      `${MANAGE}/programs/${program.id}/admission-requirements`
    ),
    getJson<Fee[]>(`${MANAGE}/programs/${program.id}/fees`),
  ])
  return { program, requirements, fees }
}

function admissionChip(requirements: Requirements): [string, string] {
  if (requirements.status === "published") return ["Publiées", OK]
  const filled =
    !!requirements.bac_sections?.length ||
    requirements.min_bac_average !== null ||
    !!requirements.prerequisites
  if (requirements.status === "archived") return ["Archivées", NONE]
  return filled ? ["Brouillon", WAIT] : ["À saisir", NONE]
}

function feeChip(fees: Fee[]): [string, string] {
  const published = fees.filter((fee) => fee.status === "published").length
  if (published > 0)
    return [`${published} publié${published > 1 ? "s" : ""}`, OK]
  const drafts = fees.filter((fee) => fee.status === "draft")
  if (drafts.length > 0) {
    const demo = drafts.every((fee) => fee.is_demo) ? " démo" : ""
    return [
      `${drafts.length} brouillon${drafts.length > 1 ? "s" : ""}${demo}`,
      WAIT,
    ]
  }
  return ["Aucun tarif", NONE]
}

function CatalogueContent({ user }: { user: User }) {
  const isAdmin = user.role === "admin"
  const [rows, setRows] = useState<Row[] | null>(null)
  const [institutions, setInstitutions] = useState<Institution[]>([])
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>("all")
  const [search, setSearch] = useState("")
  const [institution, setInstitution] = useState("")
  const [type, setType] = useState("")
  const [editing, setEditing] = useState<Program | null | undefined>(undefined)
  const [pending, setPending] = useState<Pending | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const page = await getJson<{ items: Program[] }>(
          `${MANAGE}/programs?size=100`
        )
        const loaded = await Promise.all(page.items.map(loadRow))
        if (cancelled) return
        setRows(loaded)
        setError(null)
      } catch (e) {
        if (cancelled) return
        setError((e as Error).message)
        setRows([])
      }
    }
    void load()
    void getJson<{ items: Institution[] }>("/institutions?size=100").then(
      (page) => !cancelled && setInstitutions(page.items),
      () => !cancelled && setInstitutions([])
    )
    return () => {
      cancelled = true
    }
  }, [])

  const codeOf = useMemo(
    () => new Map(institutions.map((i) => [i.id, i.code])),
    [institutions]
  )

  const all = rows ?? []
  const count = (status: Status) =>
    all.filter((row) => row.program.status === status).length
  const offered = all.filter((row) => isOffered(row.program)).length
  const feesPublished = all.flatMap((row) =>
    row.fees.filter((fee) => fee.status === "published")
  ).length
  const demoDrafts = all.flatMap((row) =>
    row.fees.filter((fee) => fee.status === "draft" && fee.is_demo)
  ).length

  const term = search.trim().toLowerCase()
  const visible = all.filter(
    ({ program }) =>
      (tab === "all" || program.status === tab) &&
      (!institution || program.institution_id === institution) &&
      (!type || program.type === type) &&
      (!term ||
        program.name.toLowerCase().includes(term) ||
        program.code.toLowerCase().includes(term) ||
        (program.field ?? "").toLowerCase().includes(term))
  )

  function replace(program: Program) {
    setRows((current) =>
      (current ?? []).map((row) =>
        row.program.id === program.id ? { ...row, program } : row
      )
    )
  }

  async function act(program: Program, action: "publish" | "archive") {
    setBusyId(program.id)
    const result = await send<Program>(
      `${MANAGE}/programs/${program.id}/${action}`,
      "POST"
    )
    setBusyId(null)
    if (!result.ok) {
      setError(result.error)
      return
    }
    setError(null)
    replace(result.data)
  }

  function askArchive(program: Program) {
    setPending({
      title: "Archiver la formation ?",
      text: `« ${program.name} » ne sera plus proposée aux candidats ni citée par l'assistant. Elle reste dans l'historique et peut être remise en brouillon en la modifiant.`,
      label: "Archiver",
      danger: true,
      run: () => act(program, "archive"),
    })
  }

  async function saved(program: Program) {
    const exists = all.some((row) => row.program.id === program.id)
    setEditing(undefined)
    if (exists) replace(program)
    else {
      const row = await loadRow(program)
      setRows((current) => [row, ...(current ?? [])])
    }
  }

  const tabs: { value: Tab; label: string }[] = [
    { value: "all", label: `Toutes · ${all.length}` },
    { value: "published", label: `Publiées · ${count("published")}` },
    { value: "draft", label: `Brouillons · ${count("draft")}` },
    { value: "archived", label: `Archivées · ${count("archived")}` },
  ]

  return (
    <StaffShell
      title="Formations et tarifs"
      description="Le catalogue que voient les candidats et l'assistant : formations, programme, conditions d'admission et frais de scolarité."
      actions={
        <button
          type="button"
          onClick={() => setEditing(null)}
          className={PRIMARY}
        >
          <Plus className="size-4" aria-hidden="true" />
          Nouvelle formation
        </button>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi
          value={all.length}
          label="Formations dans votre périmètre"
          tone="bg-secondary text-primary"
        />
        <Kpi
          value={offered}
          label="Publiées et en cours de validité"
          tone={OK}
          delay={60}
        />
        <Kpi
          value={count("draft")}
          label={
            count("draft") > 1 ? "Brouillons à publier" : "Brouillon à publier"
          }
          tone={WAIT}
          delay={120}
        />
        <Kpi
          value={feesPublished}
          label={
            demoDrafts > 0
              ? `Tarifs publiés (${demoDrafts} brouillon${demoDrafts > 1 ? "s" : ""} de démonstration)`
              : "Tarifs publiés"
          }
          tone="bg-ochre/15 text-ochre-strong dark:text-ochre"
          delay={180}
        />
      </div>

      <p className="flex animate-in items-start gap-3 rounded-2xl border border-border bg-secondary/50 px-5 py-4 text-sm leading-relaxed text-muted-foreground duration-500 fill-mode-both [animation-delay:240ms] fade-in">
        <Info
          className="mt-0.5 size-4 shrink-0 text-primary dark:text-foreground"
          aria-hidden="true"
        />
        <span>
          Formations, spécialités, matières, conditions d&apos;admission et
          tarifs suivent le même cycle :{" "}
          <strong className="text-foreground">
            brouillon → publié → archivé
          </strong>
          . Seul ce qui est publié et en cours de validité est visible des
          candidats et de l&apos;assistant. Les tarifs et l&apos;admission
          exigent en plus une source officielle.
        </span>
      </p>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-1 flex-wrap items-center gap-2.5">
          <div className="relative w-full max-w-56">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Rechercher une formation…"
              aria-label="Rechercher une formation"
              className={cn(FILTER, "w-full pl-9")}
            />
          </div>
          {isAdmin && (
            <select
              value={institution}
              onChange={(e) => setInstitution(e.target.value)}
              aria-label="Établissement"
              className={FILTER}
            >
              <option value="">Tous les établissements</option>
              {institutions.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.code}
                </option>
              ))}
            </select>
          )}
          <select
            value={type}
            onChange={(e) => setType(e.target.value)}
            aria-label="Type"
            className={FILTER}
          >
            <option value="">Tous les types</option>
            {PROGRAM_TYPES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <Segmented
          value={tab}
          options={tabs}
          onChange={setTab}
          label="Statut de publication"
        />
      </div>

      <ErrorLine message={error} />

      <div className="overflow-x-auto rounded-2xl border border-border bg-card">
        <table className="w-full min-w-[960px] text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className={TH}>Formation</th>
              <th className={TH}>Type · durée</th>
              <th className={TH}>Publication</th>
              <th className={TH}>Admission</th>
              <th className={TH}>Tarifs</th>
              <th className={cn(TH, "text-right")}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {rows === null &&
              [0, 1, 2].map((i) => (
                <tr key={i}>
                  <td colSpan={6} className={TD}>
                    <div className="h-10 animate-pulse rounded-lg bg-muted" />
                  </td>
                </tr>
              ))}
            {visible.map(({ program, requirements, fees }, index) => {
              const [admission, admissionTone] = admissionChip(requirements)
              const [fee, feeTone] = feeChip(fees)
              const busy = busyId === program.id
              return (
                <tr
                  key={program.id}
                  style={{ animationDelay: `${Math.min(index, 8) * 40}ms` }}
                  className="animate-in transition-colors duration-300 fill-mode-both fade-in slide-in-from-bottom-1 hover:bg-muted/40"
                >
                  <td className={TD}>
                    <div className="flex items-center gap-3">
                      <span className="rounded-md bg-deep px-2 py-1 text-[11px] font-bold tracking-wide text-deep-foreground">
                        {codeOf.get(program.institution_id) ?? "—"}
                      </span>
                      <span className="flex flex-col">
                        <Link
                          href={`/catalogue/${program.id}`}
                          className="font-semibold text-foreground hover:text-primary hover:underline dark:hover:text-ochre"
                        >
                          {program.name}
                        </Link>
                        <span className="text-xs text-muted-foreground">
                          {program.code}
                          {program.field ? ` · ${program.field}` : ""}
                        </span>
                      </span>
                    </div>
                  </td>
                  <td
                    className={cn(
                      TD,
                      "whitespace-nowrap text-muted-foreground"
                    )}
                  >
                    {typeLabel(program.type)} · {program.duration_years} an
                    {program.duration_years > 1 ? "s" : ""}
                  </td>
                  <td className={TD}>
                    <Publication entry={program} feminine />
                  </td>
                  <td className={TD}>
                    <span className={cn(CHIP, admissionTone)}>{admission}</span>
                  </td>
                  <td className={TD}>
                    <span className={cn(CHIP, feeTone)}>{fee}</span>
                  </td>
                  <td className={TD}>
                    <div className="flex items-center justify-end gap-1.5">
                      {program.status === "draft" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void act(program, "publish")}
                          className={cn(
                            SMALL,
                            "bg-success/10 text-success hover:bg-success/20 disabled:opacity-50"
                          )}
                        >
                          Publier
                        </button>
                      )}
                      {program.status === "published" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => askArchive(program)}
                          className={cn(
                            SMALL,
                            "text-muted-foreground hover:bg-muted hover:text-foreground disabled:opacity-50"
                          )}
                        >
                          Archiver
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setEditing(program)}
                        className={cn(
                          SMALL,
                          "bg-secondary text-primary hover:bg-accent dark:text-foreground"
                        )}
                      >
                        Modifier
                      </button>
                      <Link
                        href={`/catalogue/${program.id}`}
                        aria-label={`Ouvrir la fiche de ${program.name}`}
                        className="group flex size-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                      >
                        <ChevronRight
                          className="size-4 transition-transform group-hover:translate-x-0.5"
                          aria-hidden="true"
                        />
                      </Link>
                    </div>
                  </td>
                </tr>
              )
            })}
            {rows !== null && visible.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className={cn(TD, "py-12 text-center text-muted-foreground")}
                >
                  {tab === "archived"
                    ? "Aucune formation archivée. Une formation archivée n'est plus proposée aux candidats mais reste dans l'historique."
                    : "Aucune formation ne correspond à ces filtres."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-muted-foreground">
        {isAdmin
          ? "Administrateur : les formations de tous les établissements."
          : "Responsable académique : seules les formations de ton établissement apparaissent."}
      </p>

      {editing !== undefined && (
        <ProgramForm
          user={user}
          program={editing}
          institutions={institutions}
          onClose={() => setEditing(undefined)}
          onSaved={(program) => void saved(program)}
        />
      )}

      {pending && (
        <Confirm
          title={pending.title}
          text={pending.text}
          label={pending.label}
          danger={pending.danger}
          onClose={() => setPending(null)}
          onConfirm={() => {
            const run = pending.run
            setPending(null)
            void run()
          }}
        />
      )}
    </StaffShell>
  )
}

function CatalogueGate() {
  const { user } = useAuth()
  if (!user) return null
  return <CatalogueContent user={user} />
}

export default function CataloguePage() {
  // SA-96 : le catalogue est géré par les responsables académiques (leur établissement) et l'admin.
  return (
    <RequireRole roles={["academic_manager", "admin"]}>
      <CatalogueGate />
    </RequireRole>
  )
}
