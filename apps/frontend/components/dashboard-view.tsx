"use client"

import {
  Archive,
  ArrowRight,
  Clock,
  FileText,
  Globe,
  GraduationCap,
  MessagesSquare,
  Plus,
  type LucideIcon,
} from "lucide-react"
import { motion } from "motion/react"
import NextLink from "next/link"
import { useEffect, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { LoginBackdrop } from "@/components/login-scene"
import { Reveal } from "@/components/motion"
import { ROLE_LABELS } from "@/lib/auth"
import { indexingState, type Sync } from "@/lib/documents"
import { cn } from "@/lib/utils"

export type DocumentItem = {
  id: string
  title: string
  version: number
  created_at: string
  last_sync?: Sync | null
}
export type DashboardData = {
  documents: DocumentItem[]
  activeTotal: number
  availableTotal: number
  archivedTotal: number
  programsTotal: number
  institutionsCount: number
}

function useCountUp(target: number, duration = 1200): number {
  const [value, setValue] = useState(0)
  useEffect(() => {
    let frame = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration)
      setValue(Math.round(target * (1 - Math.pow(1 - t, 3))))
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target, duration])
  return value
}

function Kpi({
  label,
  value,
  note,
  icon: Icon,
  warning = false,
}: {
  label: string
  value: number | null
  note: string
  icon: LucideIcon
  warning?: boolean
}) {
  const shown = useCountUp(value ?? 0)
  return (
    <div className="flex h-full flex-col gap-3 rounded-2xl border border-t-[3px] border-border border-t-primary bg-card p-5 transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_18px_36px_-22px_rgb(10_35_66/50%)]">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-muted-foreground">
          {label}
        </span>
        <span className="flex size-9 items-center justify-center rounded-lg bg-secondary text-primary">
          <Icon aria-hidden="true" className="size-[18px]" />
        </span>
      </div>
      <span
        className={cn(
          "font-heading text-4xl leading-none font-semibold tabular-nums",
          warning && value ? "text-warning" : "text-deep dark:text-foreground"
        )}
      >
        {value === null ? "—" : shown}
      </span>
      <span className="text-xs font-semibold text-muted-foreground">
        {note}
      </span>
    </div>
  )
}

const SHORTCUTS: {
  href: string
  title: string
  text: string
  icon: LucideIcon
}[] = [
  {
    href: "/documents",
    title: "Documents officiels",
    text: "Ajouter, remplacer ou retirer les sources sur lesquelles l'assistant s'appuie.",
    icon: FileText,
  },
  {
    href: "/chat",
    title: "Assistant d'orientation",
    text: "Tester les réponses données aux candidats, en français, dialecte ou arabizi.",
    icon: MessagesSquare,
  },
  {
    href: "/#formations",
    title: "Catalogue public",
    text: "Voir les formations IIT et ISB telles que les candidats les découvrent.",
    icon: Globe,
  },
]

export function DashboardView({
  data,
  children,
}: {
  data: DashboardData
  children?: React.ReactNode
}) {
  const { user } = useAuth()
  const { documents } = data
  // SA-94: a failed run is not "pending" (it waits for a fix or a retry).
  const failed = documents.filter(
    (d) => indexingState(d.last_sync) === "failed"
  ).length
  const pending = documents.filter((d) =>
    ["pending", "running", "never"].includes(indexingState(d.last_sync))
  ).length
  const percent = data.activeTotal
    ? Math.round((data.availableTotal / data.activeTotal) * 100)
    : 0
  const shownPercent = useCountUp(percent, 1400)

  if (!user) return null
  const ownInstitution = user.role === "academic_manager"
  const greeting = new Date().getHours() < 18 ? "Bonjour" : "Bonsoir"

  const recent = [...documents]
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .slice(0, 5)
  const today = new Date().toLocaleDateString("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  })

  return (
    <main className="flex min-w-0 flex-1 flex-col gap-8 px-5 py-8 md:px-10">
      <Reveal>
        <section
          aria-labelledby="bonjour"
          className="relative isolate flex flex-wrap items-center justify-between gap-7 overflow-hidden rounded-3xl bg-deep px-7 py-9 text-deep-foreground shadow-[0_30px_60px_-36px_rgb(10_35_66/80%)] md:px-10"
        >
          <LoginBackdrop />
          <div className="flex max-w-xl flex-col">
            <span className="self-start rounded-full border border-ochre/35 bg-ochre/15 px-3 py-1 text-xs font-semibold tracking-wide text-ochre uppercase first-letter:uppercase">
              {today}
            </span>
            <h1
              id="bonjour"
              className="mt-4 font-heading text-4xl leading-tight font-semibold text-white md:text-[2.6rem]"
            >
              {greeting}, {ROLE_LABELS[user.role]}
            </h1>
            <motion.span
              aria-hidden="true"
              initial={{ width: 0 }}
              animate={{ width: 48 }}
              transition={{ duration: 0.8, delay: 0.4 }}
              className="mt-3.5 block h-1 rounded-full bg-ochre"
            />
            <p className="mt-3.5 text-[15px] leading-7 text-deep-foreground/80">
              {ownInstitution
                ? "Catalogue des formations et documents officiels de votre établissement, utilisés par l'assistant d'orientation."
                : "Catalogue des formations et documents officiels utilisés par l'assistant d'orientation, pour tout le groupe."}
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <NextLink
                href="/documents"
                className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-ochre px-5 text-sm font-semibold text-deep transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_24px_-12px_var(--ochre)]"
              >
                <Plus aria-hidden="true" className="size-4" />
                Ajouter un document
              </NextLink>
              <NextLink
                href="/chat"
                className="inline-flex min-h-11 items-center rounded-xl border border-white/25 bg-white/10 px-5 text-sm font-semibold text-white transition-colors hover:bg-white/20"
              >
                Tester l&apos;assistant
              </NextLink>
            </div>
          </div>

          <div className="flex items-center gap-6 rounded-2xl border border-white/20 bg-white/10 p-6 backdrop-blur-md">
            <div
              role="img"
              aria-label={`${percent} % des documents disponibles pour l'assistant`}
              className="relative flex size-28 shrink-0 items-center justify-center rounded-full"
              style={{
                background: `conic-gradient(var(--ochre) ${shownPercent * 3.6}deg, rgb(255 255 255 / 15%) 0)`,
              }}
            >
              <span className="flex size-[5.5rem] flex-col items-center justify-center rounded-full bg-deep">
                <span className="font-heading text-2xl leading-none font-semibold text-white">
                  {shownPercent} %
                </span>
                <span className="mt-1 text-[11px] text-white/75">
                  disponibles
                </span>
              </span>
            </div>
            <div className="flex flex-col gap-2.5 text-sm">
              <span className="text-xs font-semibold tracking-wide text-ochre uppercase">
                Base de l&apos;assistant
              </span>
              <span className="text-white">
                <strong className="font-heading text-xl">
                  {data.availableTotal}
                </strong>{" "}
                documents utilisables
              </span>
              <span className="text-deep-foreground/75">
                <strong className="font-heading text-xl text-white">
                  {pending}
                </strong>{" "}
                en attente d&apos;indexation
              </span>
              {data.availableTotal === 0 && (
                <span className="max-w-52 text-xs text-ochre">
                  Aucun document disponible : l&apos;assistant ne peut citer
                  aucune source officielle.
                </span>
              )}
            </div>
          </div>
        </section>
      </Reveal>

      <section aria-labelledby="indicateurs" className="flex flex-col gap-3.5">
        <h2 id="indicateurs" className="font-heading text-xl font-semibold">
          Indicateurs
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {[
            {
              label: "Documents actifs",
              value: data.activeTotal,
              note: ownInstitution ? "Votre établissement" : "Tout le groupe",
              icon: FileText,
            },
            {
              label: "Disponibles pour l'assistant",
              value: data.availableTotal,
              note: "Publiés et en cours de validité",
              icon: FileText,
            },
            {
              label: "En attente d'indexation",
              value: pending,
              note: failed
                ? `${failed} en échec, voir le suivi ci-dessous`
                : pending
                  ? "Pas encore lus par l'assistant"
                  : "Tout est indexé",
              icon: Clock,
              warning: true,
            },
            {
              label: "Documents retirés",
              value: data.archivedTotal,
              note: "Archivés, plus utilisés",
              icon: Archive,
            },
            {
              label: "Formations publiées",
              value: data.programsTotal,
              note: `${data.institutionsCount} établissement${data.institutionsCount > 1 ? "s" : ""}`,
              icon: GraduationCap,
            },
            {
              label: "Conversations",
              value: null,
              note: "Bientôt disponible",
              icon: MessagesSquare,
            },
          ].map((kpi, i) => (
            <Reveal key={kpi.label} delay={0.1 + i * 0.08}>
              <Kpi {...kpi} />
            </Reveal>
          ))}
        </div>
      </section>

      {children}

      <section aria-labelledby="acces" className="flex flex-col gap-3.5">
        <h2 id="acces" className="font-heading text-xl font-semibold">
          Accès rapides
        </h2>
        <div className="grid gap-4 md:grid-cols-3">
          {SHORTCUTS.map(({ href, title, text, icon: Icon }, i) => (
            <Reveal key={href} delay={0.2 + i * 0.08}>
              <NextLink
                href={href}
                className="group flex h-full flex-col gap-3 rounded-2xl border border-border bg-card p-6 transition-all duration-300 hover:-translate-y-1 hover:border-primary/40 hover:shadow-[0_18px_36px_-22px_rgb(10_35_66/50%)]"
              >
                <span className="flex size-11 items-center justify-center rounded-xl bg-secondary text-primary transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-6">
                  <Icon aria-hidden="true" className="size-5" />
                </span>
                <span className="text-lg font-semibold">{title}</span>
                <span className="flex-1 text-sm leading-6 text-muted-foreground">
                  {text}
                </span>
                <span className="flex items-center gap-1.5 text-sm font-semibold text-primary">
                  Ouvrir
                  <ArrowRight
                    aria-hidden="true"
                    className="size-4 transition-transform group-hover:translate-x-1"
                  />
                </span>
              </NextLink>
            </Reveal>
          ))}
        </div>
      </section>

      <Reveal delay={0.1}>
        <section
          aria-labelledby="recents"
          className="overflow-hidden rounded-2xl border border-border bg-card"
        >
          <div className="flex items-center justify-between gap-3 border-b px-6 py-4">
            <h2 id="recents" className="font-heading text-xl font-semibold">
              Documents récents
            </h2>
            <NextLink
              href="/documents"
              className="text-sm font-semibold text-primary hover:underline"
            >
              Tout voir
            </NextLink>
          </div>
          {recent.length === 0 ? (
            <p className="px-6 py-8 text-sm text-muted-foreground">
              Aucun document pour l&apos;instant. Ajoutez un règlement ou une
              fiche de formation en PDF.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[32rem] text-sm">
                <thead className="bg-muted text-left text-muted-foreground">
                  <tr>
                    <th className="px-6 py-3 font-semibold">Titre</th>
                    <th className="px-6 py-3 font-semibold">Ajouté le</th>
                    <th className="px-6 py-3 font-semibold">Statut</th>
                  </tr>
                </thead>
                <tbody>
                  {recent.map((doc) => (
                    <tr
                      key={doc.id}
                      className="border-t transition-colors hover:bg-muted/50"
                    >
                      <td className="px-6 py-3.5 font-medium">{doc.title}</td>
                      <td className="px-6 py-3.5 text-muted-foreground">
                        {new Date(doc.created_at).toLocaleDateString("fr-FR")}
                      </td>
                      <td className="px-6 py-3.5">
                        {indexingState(doc.last_sync) === "failed" ? (
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-destructive/10 px-2.5 py-1 text-xs font-semibold text-destructive">
                            <span className="size-1.5 rounded-full bg-destructive" />
                            Échec
                          </span>
                        ) : indexingState(doc.last_sync) === "succeeded" ? (
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-success/10 px-2.5 py-1 text-xs font-semibold text-success">
                            <span className="size-1.5 rounded-full bg-success" />
                            Indexé (v{doc.version})
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-warning/10 px-2.5 py-1 text-xs font-semibold text-warning">
                            <span className="size-1.5 animate-pulse rounded-full bg-warning" />
                            En attente
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </Reveal>

      <p className="text-sm text-muted-foreground">
        Les indicateurs de candidatures et de conversion apparaîtront ici avec
        le module de préinscription.
      </p>
    </main>
  )
}
