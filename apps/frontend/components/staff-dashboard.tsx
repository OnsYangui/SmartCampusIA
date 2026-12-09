"use client"

import { CircleAlert, GraduationCap } from "lucide-react"
import Image from "next/image"
import { useEffect, useState } from "react"

import {
  DashboardView,
  type DashboardData,
  type DocumentItem,
} from "@/components/dashboard-view"
import { useI18n } from "@/components/i18n-provider"
import { IndexingMonitor } from "@/components/indexing-monitor"
import { StaffShell } from "@/components/staff-shell"
import { apiFetch } from "@/lib/auth"
import { INSTITUTIONS } from "@/lib/institutions"

type Program = {
  id: string
  type: string
  institution: { id: string; code: string; name: string }
}
type Page<T> = { items: T[]; total: number }

type Data = DashboardData & { programs: Program[] }

async function getPage<T>(path: string): Promise<Page<T>> {
  const response = await apiFetch(path)
  if (!response.ok) throw new Error(String(response.status))
  return response.json()
}

function Panel({
  title,
  children,
}: {
  title: string
  children: React.ReactNode
}) {
  return (
    <section className="flex flex-col gap-5 rounded-2xl border bg-card p-6">
      <h2 className="font-heading text-xl font-semibold">{title}</h2>
      {children}
    </section>
  )
}

function Skeleton() {
  return (
    <div role="status" className="flex flex-col gap-6">
      <span className="sr-only">Chargement du tableau de bord…</span>
      <div className="h-64 animate-pulse rounded-3xl bg-muted" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="h-36 animate-pulse rounded-2xl bg-muted" />
        ))}
      </div>
    </div>
  )
}

export function StaffDashboard() {
  const { t } = useI18n()
  const [data, setData] = useState<Data | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([
      getPage<Program>("/programs?size=100"),
      getPage<DocumentItem>("/documents?status=active&size=100"),
      getPage<DocumentItem>("/documents?status=archived&size=1"),
      getPage<DocumentItem>("/documents?available=true&size=1"),
    ])
      .then(([programs, active, archived, available]) => {
        if (!cancelled)
          setData({
            programs: programs.items,
            programsTotal: programs.total,
            institutionsCount: new Set(
              programs.items.map((p) => p.institution.code)
            ).size,
            documents: active.items,
            activeTotal: active.total,
            archivedTotal: archived.total,
            availableTotal: available.total,
          })
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [])

  // Once loaded, the view draws its own header: the shell only needs a title before that.
  return (
    <StaffShell title={data ? undefined : "Tableau de bord"}>
      {data ? (
        <DashboardView data={data}>
          <IndexingMonitor />
          <ProgramsByInstitution
            programs={data.programs}
            typeLabels={t.programTypes}
          />
        </DashboardView>
      ) : failed ? (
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
      ) : (
        <Skeleton />
      )}
    </StaffShell>
  )
}

function ProgramsByInstitution({
  programs,
  typeLabels,
}: {
  programs: Program[]
  typeLabels: Record<string, string>
}) {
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

  return (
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
                      .map(([type, n]) => `${typeLabels[type] ?? type} (${n})`)
                      .join(", ")}
                  </span>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </Panel>
  )
}
