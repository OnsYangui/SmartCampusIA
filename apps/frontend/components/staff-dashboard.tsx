"use client"

import {
  ArrowUpRight,
  CircleAlert,
  FilePlus2,
  FileText,
  GraduationCap,
  MessagesSquare,
} from "lucide-react"
import Image from "next/image"
import Link from "next/link"
import { useEffect, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { useI18n } from "@/components/i18n-provider"
import { StaffShell } from "@/components/staff-shell"
import { Button } from "@/components/ui/button"
import { apiFetch } from "@/lib/auth"
import { INSTITUTIONS } from "@/lib/institutions"

type Program = {
  id: string
  type: string
  institution: { id: string; code: string; name: string }
}
type DocumentItem = {
  id: string
  title: string
  version: number
  created_at: string
}
type Page<T> = { items: T[]; total: number }

type Data = {
  programs: Page<Program>
  active: Page<DocumentItem>
  archivedTotal: number
}

async function getPage<T>(path: string): Promise<Page<T>> {
  const response = await apiFetch(path)
  if (!response.ok) throw new Error(String(response.status))
  return response.json()
}

function greeting(): string {
  return new Date().getHours() < 18 ? "Bonjour" : "Bonsoir"
}

function Tile({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string
  value: number
  hint: string
  tone?: "default" | "warning"
}) {
  return (
    <div className="flex flex-col gap-1 rounded-xl border bg-card p-4 sm:p-5">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span
        className={
          tone === "warning" && value > 0
            ? "font-heading text-4xl font-semibold text-warning tabular-nums"
            : "font-heading text-4xl font-semibold text-primary tabular-nums dark:text-foreground"
        }
      >
        {value}
      </span>
      <span className="text-xs text-muted-foreground">{hint}</span>
    </div>
  )
}

function Panel({
  title,
  action,
  children,
}: {
  title: string
  action?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <section className="flex flex-col gap-5 rounded-xl border bg-card p-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-heading text-lg font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function Skeleton() {
  return (
    <div aria-hidden="true" className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-32 animate-pulse rounded-xl bg-muted" />
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="h-72 animate-pulse rounded-xl bg-muted lg:col-span-3" />
        <div className="h-72 animate-pulse rounded-xl bg-muted lg:col-span-2" />
      </div>
    </div>
  )
}

export function StaffDashboard() {
  const { user } = useAuth()
  const { t } = useI18n()
  const [data, setData] = useState<Data | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([
      getPage<Program>("/programs?size=100"),
      getPage<DocumentItem>("/documents?status=active&size=100"),
      getPage<DocumentItem>("/documents?status=archived&size=1"),
    ])
      .then(([programs, active, archived]) => {
        if (!cancelled)
          setData({ programs, active, archivedTotal: archived.total })
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  if (!user) return null
  const ownInstitution = user.role === "academic_manager"

  return (
    <StaffShell
      title={`${greeting()}, voici l'état de la plateforme`}
      description={
        ownInstitution
          ? "Catalogue des formations et documents officiels de votre établissement, utilisés par l'assistant d'orientation."
          : "Catalogue des formations et documents officiels utilisés par l'assistant d'orientation, pour tout le groupe."
      }
      actions={
        <Button
          size="xl"
          nativeButton={false}
          render={<Link href="/documents" />}
        >
          <FilePlus2 aria-hidden="true" />
          Ajouter un document
        </Button>
      }
    >
      {failed ? (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-5 text-sm"
        >
          <CircleAlert
            className="mt-0.5 size-5 shrink-0 text-destructive"
            aria-hidden="true"
          />
          <div className="flex flex-col gap-1">
            <p className="font-semibold">
              Les données n&apos;ont pas pu être chargées.
            </p>
            <p className="text-muted-foreground">
              Vérifiez que l&apos;API et la base de données sont démarrées, puis
              rechargez la page.
            </p>
          </div>
        </div>
      ) : !data ? (
        <Skeleton />
      ) : (
        <Overview
          data={data}
          typeLabels={t.programTypes}
          ownInstitution={ownInstitution}
        />
      )}
    </StaffShell>
  )
}

function Overview({
  data,
  typeLabels,
  ownInstitution,
}: {
  data: Data
  typeLabels: Record<string, string>
  ownInstitution: boolean
}) {
  const programs = data.programs.items
  const documents = data.active.items
  const indexed = documents.filter((d) => d.version > 0).length
  const pending = documents.length - indexed
  const indexedShare = documents.length
    ? Math.round((indexed / documents.length) * 100)
    : 0

  const byInstitution = new Map<
    string,
    { name: string; count: number; types: Map<string, number> }
  >()
  for (const program of programs) {
    const entry = byInstitution.get(program.institution.code) ?? {
      name: program.institution.name,
      count: 0,
      types: new Map<string, number>(),
    }
    entry.count += 1
    entry.types.set(program.type, (entry.types.get(program.type) ?? 0) + 1)
    byInstitution.set(program.institution.code, entry)
  }
  const institutions = [...byInstitution.entries()].sort(
    (a, b) => b[1].count - a[1].count
  )
  const largest = institutions[0]?.[1].count ?? 1

  const recent = [...documents]
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .slice(0, 5)

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Tile
          label="Formations au catalogue"
          value={data.programs.total}
          hint={`${institutions.length} établissement${institutions.length > 1 ? "s" : ""}`}
        />
        <Tile
          label="Documents actifs"
          value={data.active.total}
          hint={ownInstitution ? "Votre établissement" : "Tout le groupe"}
        />
        <Tile
          label="En attente d'indexation"
          value={pending}
          hint={pending ? "Pas encore lus par l'assistant" : "Tout est indexé"}
          tone="warning"
        />
        <Tile
          label="Documents retirés"
          value={data.archivedTotal}
          hint="Archivés, plus utilisés"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="min-w-0 lg:col-span-3">
          <Panel title="Formations par établissement">
            {institutions.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Aucune formation publiée pour le moment.
              </p>
            ) : (
              <ul className="flex flex-col gap-5">
                {institutions.map(([code, entry]) => {
                  const logo = INSTITUTIONS.find((i) => i.code === code)?.logo
                  return (
                    <li key={code} className="flex items-center gap-4">
                      <span className="flex size-12 shrink-0 items-center justify-center rounded-lg border bg-white p-1.5">
                        {logo ? (
                          <Image
                            src={logo}
                            alt=""
                            width={96}
                            height={96}
                            className="h-full w-auto object-contain"
                          />
                        ) : (
                          <GraduationCap
                            className="size-5 text-iit"
                            aria-hidden="true"
                          />
                        )}
                      </span>
                      <div className="flex min-w-0 flex-1 flex-col gap-2">
                        <div className="flex items-baseline justify-between gap-3">
                          <span className="truncate text-sm font-semibold">
                            {entry.name}
                          </span>
                          <span className="shrink-0 text-sm text-muted-foreground tabular-nums">
                            {entry.count} formation{entry.count > 1 ? "s" : ""}
                          </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-muted">
                          <div
                            className={
                              code === "ISB"
                                ? "h-full rounded-full bg-isb"
                                : "h-full rounded-full bg-iit"
                            }
                            style={{
                              width: `${(entry.count / largest) * 100}%`,
                            }}
                          />
                        </div>
                        <span className="text-xs text-muted-foreground">
                          {[...entry.types.entries()]
                            .map(
                              ([type, n]) =>
                                `${typeLabels[type] ?? type} (${n})`
                            )
                            .join(", ")}
                        </span>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </Panel>
        </div>

        <div className="min-w-0 lg:col-span-2">
          <Panel title="Base de l'assistant">
            <div className="flex flex-col gap-3">
              <div className="flex items-baseline justify-between">
                <span className="text-sm text-muted-foreground">
                  Documents indexés
                </span>
                <span className="font-heading text-2xl font-semibold tabular-nums">
                  {indexedShare} %
                </span>
              </div>
              <div
                role="progressbar"
                aria-label="Part des documents indexés"
                aria-valuenow={indexedShare}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-2.5 overflow-hidden rounded-full bg-muted"
              >
                <div
                  className="h-full rounded-full bg-ochre"
                  style={{ width: `${indexedShare}%` }}
                />
              </div>
              <p className="text-sm text-muted-foreground">
                {documents.length === 0
                  ? "Aucun document actif : l'assistant ne peut citer aucune source officielle."
                  : `${indexed} sur ${documents.length} peuvent être cités dans les réponses aux candidats.`}
              </p>
            </div>
            <div className="flex flex-col gap-2 border-t pt-4">
              <Link
                href="/documents"
                className="group flex items-center gap-3 rounded-lg p-2 text-sm font-medium hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
              >
                <FileText className="size-4 text-iit" aria-hidden="true" />
                Gérer les documents
                <ArrowUpRight
                  className="ms-auto size-4 text-muted-foreground group-hover:text-foreground"
                  aria-hidden="true"
                />
              </Link>
              <Link
                href="/chat"
                className="group flex items-center gap-3 rounded-lg p-2 text-sm font-medium hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
              >
                <MessagesSquare
                  className="size-4 text-iit"
                  aria-hidden="true"
                />
                Tester l&apos;assistant
                <ArrowUpRight
                  className="ms-auto size-4 text-muted-foreground group-hover:text-foreground"
                  aria-hidden="true"
                />
              </Link>
            </div>
          </Panel>
        </div>
      </div>

      <Panel
        title="Derniers documents ajoutés"
        action={
          <Link
            href="/documents"
            className="text-sm font-medium text-primary hover:underline dark:text-foreground"
          >
            Tout voir
          </Link>
        }
      >
        {recent.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Aucun document pour l&apos;instant. Ajoutez un règlement ou une
            fiche de formation en PDF.
          </p>
        ) : (
          <ul className="flex flex-col divide-y">
            {recent.map((doc) => (
              <li
                key={doc.id}
                className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3 first:pt-0 last:pb-0"
              >
                <span className="min-w-0 flex-1 truncate text-sm font-medium">
                  {doc.title}
                </span>
                <span className="text-xs text-muted-foreground">
                  {new Date(doc.created_at).toLocaleDateString("fr-FR", {
                    day: "2-digit",
                    month: "short",
                    year: "numeric",
                  })}
                </span>
                {doc.version > 0 ? (
                  <span className="rounded-full bg-success/10 px-2.5 py-0.5 text-xs font-medium text-success">
                    Version {doc.version} indexée
                  </span>
                ) : (
                  <span className="rounded-full bg-warning/10 px-2.5 py-0.5 text-xs font-medium text-warning">
                    En attente
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <p className="text-sm text-muted-foreground">
        Les indicateurs de candidatures et de conversion apparaîtront ici avec
        le module de préinscription.
      </p>
    </div>
  )
}
