"use client"

import { ArrowLeft, BookOpen, ClipboardCheck, Wallet } from "lucide-react"
import Link from "next/link"
import { useParams } from "next/navigation"
import { useEffect, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { AdmissionPanel } from "@/components/catalog/admission-panel"
import { Curriculum } from "@/components/catalog/curriculum"
import { FeesPanel } from "@/components/catalog/fees-panel"
import { ProgramForm } from "@/components/catalog/program-form"
import {
  Confirm,
  ErrorLine,
  OUTLINE,
  PRIMARY,
  StatusBadge,
} from "@/components/catalog/ui"
import { RequireRole } from "@/components/require-role"
import { StaffShell } from "@/components/staff-shell"
import type { User } from "@/lib/auth"
import {
  MANAGE,
  getJson,
  send,
  typeLabel,
  validityText,
  type Institution,
  type Program,
} from "@/lib/catalog-admin"
import { cn } from "@/lib/utils"

type Tab = "programme" | "admission" | "tarifs"

const TABS: { value: Tab; label: string; icon: typeof BookOpen }[] = [
  {
    value: "programme",
    label: "Programme : spécialités et matières",
    icon: BookOpen,
  },
  { value: "admission", label: "Admission et prérequis", icon: ClipboardCheck },
  { value: "tarifs", label: "Tarifs", icon: Wallet },
]

function ProgramSheet({ user, id }: { user: User; id: string }) {
  const [program, setProgram] = useState<Program | null>(null)
  const [institutions, setInstitutions] = useState<Institution[]>([])
  const [error, setError] = useState<string | null>(null)
  const [missing, setMissing] = useState(false)
  const [tab, setTab] = useState<Tab>("programme")
  const [editing, setEditing] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    getJson<Program>(`${MANAGE}/programs/${id}`).then(
      (data) => !cancelled && setProgram(data),
      () => !cancelled && setMissing(true)
    )
    getJson<{ items: Institution[] }>("/institutions?size=100").then(
      (page) => !cancelled && setInstitutions(page.items),
      () => !cancelled && setInstitutions([])
    )
    return () => {
      cancelled = true
    }
  }, [id])

  async function act(action: "publish" | "archive") {
    if (!program) return
    setBusy(true)
    const result = await send<Program>(
      `${MANAGE}/programs/${program.id}/${action}`,
      "POST"
    )
    setBusy(false)
    if (!result.ok) {
      setError(result.error)
      return
    }
    setError(null)
    setProgram(result.data)
  }

  const institution = institutions.find((i) => i.id === program?.institution_id)

  return (
    <StaffShell>
      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-7 px-4 py-8 sm:px-6 lg:px-10 lg:py-10">
        <Link
          href="/catalogue"
          className="group flex w-fit items-center gap-2 text-sm font-semibold text-muted-foreground transition-colors hover:text-foreground"
        >
          <ArrowLeft
            className="size-4 transition-transform group-hover:-translate-x-0.5"
            aria-hidden="true"
          />
          Formations et tarifs
        </Link>

        {missing && (
          <p className="rounded-2xl border border-border bg-card px-6 py-12 text-center text-muted-foreground">
            Formation introuvable, ou hors de ton établissement.
          </p>
        )}

        {!program && !missing && (
          <div className="h-28 animate-pulse rounded-3xl bg-muted" />
        )}

        {program && (
          <>
            <header className="flex animate-in flex-wrap items-start justify-between gap-5 duration-500 fade-in slide-in-from-bottom-2">
              <div className="flex items-start gap-4">
                <span className="mt-1 rounded-lg bg-deep px-2.5 py-1.5 text-xs font-bold tracking-wide text-deep-foreground">
                  {institution?.code ?? "—"}
                </span>
                <div className="flex flex-col gap-2">
                  <h1 className="font-heading text-3xl font-semibold tracking-tight text-primary dark:text-foreground">
                    {program.name}
                  </h1>
                  <p className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-muted-foreground">
                    <span className="font-semibold text-foreground">
                      {program.code}
                    </span>
                    <span>
                      {typeLabel(program.type)} · {program.duration_years} an
                      {program.duration_years > 1 ? "s" : ""}
                      {program.field ? ` · ${program.field}` : ""}
                    </span>
                    <StatusBadge status={program.status} feminine />
                    <span>
                      {validityText(program.valid_from, program.valid_until)}
                    </span>
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setEditing(true)}
                  className={OUTLINE}
                >
                  Modifier
                </button>
                {program.status === "draft" && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void act("publish")}
                    className={cn(PRIMARY, "h-10")}
                  >
                    Publier
                  </button>
                )}
                {program.status === "published" && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setConfirming(true)}
                    className={OUTLINE}
                  >
                    Archiver
                  </button>
                )}
              </div>
            </header>

            <ErrorLine message={error} />

            <nav
              aria-label="Sections de la fiche"
              className="flex gap-1 overflow-x-auto border-b border-border"
            >
              {TABS.map((item) => (
                <button
                  key={item.value}
                  type="button"
                  aria-current={tab === item.value ? "page" : undefined}
                  onClick={() => setTab(item.value)}
                  className={cn(
                    "relative flex shrink-0 items-center gap-2 px-4 pt-2 pb-3 text-sm font-semibold whitespace-nowrap transition-colors",
                    tab === item.value
                      ? "text-primary dark:text-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <item.icon className="size-4" aria-hidden="true" />
                  {item.label}
                  <span
                    aria-hidden="true"
                    className={cn(
                      "absolute inset-x-3 -bottom-px h-0.5 origin-center rounded-full bg-ochre transition-transform duration-300",
                      tab === item.value ? "scale-x-100" : "scale-x-0"
                    )}
                  />
                </button>
              ))}
            </nav>

            <div
              key={tab}
              className="animate-in duration-300 fade-in slide-in-from-bottom-1"
            >
              {tab === "programme" && <Curriculum program={program} />}
              {tab === "admission" && <AdmissionPanel program={program} />}
              {tab === "tarifs" && <FeesPanel program={program} />}
            </div>
          </>
        )}

        {program && editing && (
          <ProgramForm
            user={user}
            program={program}
            institutions={institutions}
            onClose={() => setEditing(false)}
            onSaved={(saved) => {
              setEditing(false)
              setProgram(saved)
            }}
          />
        )}
        {program && confirming && (
          <Confirm
            title="Archiver la formation ?"
            text={`« ${program.name} » ne sera plus proposée aux candidats ni citée par l'assistant. Elle reste dans l'historique et peut être remise en brouillon en la modifiant.`}
            label="Archiver"
            danger
            onClose={() => setConfirming(false)}
            onConfirm={() => {
              setConfirming(false)
              void act("archive")
            }}
          />
        )}
      </main>
    </StaffShell>
  )
}

function SheetGate() {
  const { user } = useAuth()
  const { id } = useParams<{ id: string }>()
  if (!user) return null
  return <ProgramSheet key={id} user={user} id={id} />
}

export default function ProgramSheetPage() {
  return (
    <RequireRole roles={["academic_manager", "admin"]}>
      <SheetGate />
    </RequireRole>
  )
}
