"use client"

import { ArrowRight, FileText, Globe, MessagesSquare, Plus, type LucideIcon } from "lucide-react"
import { motion } from "motion/react"
import NextLink from "next/link"
import { useEffect, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { LoginBackdrop } from "@/components/login-scene"
import { Reveal } from "@/components/motion"
import { apiFetch, ROLE_LABELS } from "@/lib/auth"

type DocumentItem = { id: string; title: string; version: number; created_at: string }
type Stats = { documents: DocumentItem[]; programs: number }

async function fetchItems<T>(path: string): Promise<T[]> {
  const response = await apiFetch(path)
  if (!response.ok) return []
  const data = await response.json()
  return data.items ?? []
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

function Kpi({ label, value, note, icon: Icon }: { label: string; value: number | null; note: string; icon: LucideIcon }) {
  const shown = useCountUp(value ?? 0)
  return (
    <div className="flex h-full flex-col gap-3 rounded-2xl border border-t-[3px] border-border border-t-primary bg-card p-5 transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_18px_36px_-22px_rgb(10_35_66/50%)]">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-muted-foreground">{label}</span>
        <span className="flex size-9 items-center justify-center rounded-lg bg-secondary text-primary">
          <Icon aria-hidden="true" className="size-[18px]" />
        </span>
      </div>
      <span className="font-heading text-4xl leading-none font-semibold text-deep tabular-nums dark:text-foreground">
        {value === null ? "—" : shown}
      </span>
      <span className="text-xs font-semibold text-muted-foreground">{note}</span>
    </div>
  )
}

const SHORTCUTS: { href: string; title: string; text: string; icon: LucideIcon }[] = [
  { href: "/documents", title: "Documents officiels", text: "Ajouter, remplacer ou retirer les sources sur lesquelles l'assistant s'appuie.", icon: FileText },
  { href: "/chat", title: "Assistant d'orientation", text: "Tester les réponses données aux candidats, en français, dialecte ou arabizi.", icon: MessagesSquare },
  { href: "/#formations", title: "Catalogue public", text: "Voir les formations IIT et ISB telles que les candidats les découvrent.", icon: Globe },
]

export function DashboardView() {
  const { user } = useAuth()
  const [stats, setStats] = useState<Stats | null>(null)

  useEffect(() => {
    let cancelled = false
    void Promise.all([
      fetchItems<DocumentItem>("/documents?status=active&size=100"),
      fetchItems<unknown>("/programs?size=100"),
    ]).then(([documents, programs]) => {
      if (!cancelled) setStats({ documents, programs: programs.length })
    })
    return () => {
      cancelled = true
    }
  }, [])

  const documents = stats?.documents ?? []
  const indexed = documents.filter((d) => d.version > 0).length
  const percent = documents.length ? Math.round((indexed / documents.length) * 100) : 0
  const shownPercent = useCountUp(percent, 1400)

  if (!user) return null

  const recent = [...documents].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 5)
  const today = new Date().toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" })

  return (
    <main className="flex min-w-0 flex-1 flex-col gap-8 px-5 py-8 md:px-10">
      <Reveal>
        <section aria-labelledby="bonjour" className="relative isolate flex flex-wrap items-center justify-between gap-7 overflow-hidden rounded-3xl bg-deep px-7 py-9 text-deep-foreground shadow-[0_30px_60px_-36px_rgb(10_35_66/80%)] md:px-10">
          <LoginBackdrop />
          <div className="flex max-w-xl flex-col">
            <span className="self-start rounded-full border border-ochre/35 bg-ochre/15 px-3 py-1 text-xs font-semibold tracking-wide text-ochre uppercase first-letter:uppercase">{today}</span>
            <h1 id="bonjour" className="mt-4 font-heading text-4xl leading-tight font-semibold text-white md:text-[2.6rem]">
              Bonjour, {ROLE_LABELS[user.role]}
            </h1>
            <motion.span aria-hidden="true" initial={{ width: 0 }} animate={{ width: 48 }} transition={{ duration: 0.8, delay: 0.4 }} className="mt-3.5 block h-1 rounded-full bg-ochre" />
            <p className="mt-3.5 text-[15px] leading-7 text-deep-foreground/80">
              Pilotez les sources de l&apos;assistant et suivez le catalogue des formations IIT et ISB, depuis un seul espace.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <NextLink href="/documents" className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-ochre px-5 text-sm font-semibold text-deep transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_24px_-12px_var(--ochre)]">
                <Plus aria-hidden="true" className="size-4" />
                Ajouter un document
              </NextLink>
              <NextLink href="/chat" className="inline-flex min-h-11 items-center rounded-xl border border-white/25 bg-white/10 px-5 text-sm font-semibold text-white transition-colors hover:bg-white/20">
                Tester l&apos;assistant
              </NextLink>
            </div>
          </div>

          <div className="flex items-center gap-6 rounded-2xl border border-white/20 bg-white/10 p-6 backdrop-blur-md">
            <div role="img" aria-label={`${percent} % des documents indexés`} className="relative flex size-28 shrink-0 items-center justify-center rounded-full" style={{ background: `conic-gradient(var(--ochre) ${shownPercent * 3.6}deg, rgb(255 255 255 / 15%) 0)` }}>
              <span className="flex size-[5.5rem] flex-col items-center justify-center rounded-full bg-deep">
                <span className="font-heading text-2xl leading-none font-semibold text-white">{shownPercent} %</span>
                <span className="mt-1 text-[11px] text-white/75">indexés</span>
              </span>
            </div>
            <div className="flex flex-col gap-2.5 text-sm">
              <span className="text-xs font-semibold tracking-wide text-ochre uppercase">Base de l&apos;assistant</span>
              <span className="text-white"><strong className="font-heading text-xl">{indexed}</strong> documents utilisables</span>
              <span className="text-deep-foreground/75"><strong className="font-heading text-xl text-white">{documents.length - indexed}</strong> en attente d&apos;indexation</span>
            </div>
          </div>
        </section>
      </Reveal>

      <section aria-labelledby="indicateurs" className="flex flex-col gap-3.5">
        <h2 id="indicateurs" className="font-heading text-xl font-semibold">Indicateurs</h2>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { label: "Documents actifs", value: stats && documents.length, note: "Sources officielles", icon: FileText },
            { label: "Documents indexés", value: stats && indexed, note: "Utilisables par l'assistant", icon: FileText },
            { label: "Formations publiées", value: stats && stats.programs, note: "IIT et ISB", icon: Globe },
            { label: "Conversations", value: null, note: "Bientôt disponible", icon: MessagesSquare },
          ].map((kpi, i) => (
            <Reveal key={kpi.label} delay={0.1 + i * 0.08}>
              <Kpi {...kpi} value={kpi.value ?? null} />
            </Reveal>
          ))}
        </div>
      </section>

      <section aria-labelledby="acces" className="flex flex-col gap-3.5">
        <h2 id="acces" className="font-heading text-xl font-semibold">Accès rapides</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {SHORTCUTS.map(({ href, title, text, icon: Icon }, i) => (
            <Reveal key={href} delay={0.2 + i * 0.08}>
              <NextLink href={href} className="group flex h-full flex-col gap-3 rounded-2xl border border-border bg-card p-6 transition-all duration-300 hover:-translate-y-1 hover:border-primary/40 hover:shadow-[0_18px_36px_-22px_rgb(10_35_66/50%)]">
                <span className="flex size-11 items-center justify-center rounded-xl bg-secondary text-primary transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-6">
                  <Icon aria-hidden="true" className="size-5" />
                </span>
                <span className="text-lg font-semibold">{title}</span>
                <span className="flex-1 text-sm leading-6 text-muted-foreground">{text}</span>
                <span className="flex items-center gap-1.5 text-sm font-semibold text-primary">
                  Ouvrir
                  <ArrowRight aria-hidden="true" className="size-4 transition-transform group-hover:translate-x-1" />
                </span>
              </NextLink>
            </Reveal>
          ))}
        </div>
      </section>

      <Reveal delay={0.1}>
        <section aria-labelledby="recents" className="overflow-hidden rounded-2xl border border-border bg-card">
          <div className="flex items-center justify-between gap-3 border-b px-6 py-4">
            <h2 id="recents" className="font-heading text-xl font-semibold">Documents récents</h2>
            <NextLink href="/documents" className="text-sm font-semibold text-primary hover:underline">Tout voir</NextLink>
          </div>
          {recent.length === 0 ? (
            <p className="px-6 py-8 text-sm text-muted-foreground">{stats ? "Aucun document pour le moment." : "Chargement…"}</p>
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
                    <tr key={doc.id} className="border-t transition-colors hover:bg-muted/50">
                      <td className="px-6 py-3.5 font-medium">{doc.title}</td>
                      <td className="px-6 py-3.5 text-muted-foreground">{new Date(doc.created_at).toLocaleDateString("fr-FR")}</td>
                      <td className="px-6 py-3.5">
                        {doc.version > 0 ? (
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
    </main>
  )
}