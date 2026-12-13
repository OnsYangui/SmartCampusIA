import {
  ArrowLeft,
  BookOpen,
  ClipboardCheck,
  ExternalLink,
  FileText,
  MessagesSquare,
  Wallet,
} from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"
import { cache, type ReactNode } from "react"

import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { getProgramSheet, type ProgramSheet, type Subject } from "@/lib/catalog"
import { formatAmount, formatDate } from "@/lib/i18n"
import { getI18n } from "@/lib/i18n/server"

// One fetch per request, shared by the metadata and the page.
const loadSheet = cache(getProgramSheet)

type Props = { params: Promise<{ id: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params
  const sheet = await loadSheet(id)
  if (typeof sheet === "string") return { title: "Formation" }
  return {
    title: sheet.program.name,
    description: `${sheet.program.name} (${sheet.program.institution.code}) : programme, conditions d'admission, frais de scolarité et modalités de paiement.`,
  }
}

function Section({
  id,
  icon: Icon,
  title,
  children,
}: {
  id: string
  icon: typeof BookOpen
  title: string
  children: ReactNode
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className="scroll-mt-24 rounded-2xl border bg-card p-6 sm:p-8"
    >
      <h2
        id={`${id}-title`}
        className="flex items-center gap-3 font-heading text-xl font-semibold"
      >
        <span className="grid size-9 place-items-center rounded-lg bg-secondary text-primary dark:text-foreground">
          <Icon className="size-5" aria-hidden="true" />
        </span>
        {title}
      </h2>
      <div className="mt-6 flex flex-col gap-5">{children}</div>
    </section>
  )
}

function SourceLine({
  url,
  verifiedOn,
  label,
  verified,
  locale,
}: {
  url: string | null
  verifiedOn: string | null
  label: string
  verified: (date: string) => string
  locale: Parameters<typeof formatDate>[0]
}) {
  if (!url && !verifiedOn) return null
  return (
    <p className="text-xs text-muted-foreground">
      {url && (
        <a
          href={url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 font-medium text-primary underline underline-offset-2"
        >
          {label}
          <ExternalLink className="size-3" aria-hidden="true" />
        </a>
      )}
      {verifiedOn &&
        `${url ? ", " : ""}${verified(formatDate(locale, verifiedOn))}`}
    </p>
  )
}

function byYear(subjects: Subject[]): [number, Subject[]][] {
  const years = new Map<number, Subject[]>()
  for (const subject of subjects) {
    years.set(subject.study_year, [
      ...(years.get(subject.study_year) ?? []),
      subject,
    ])
  }
  return [...years.entries()]
    .sort(([a], [b]) => a - b)
    .map(([year, list]) => [
      year,
      list.sort(
        (a, b) =>
          (a.semester ?? 0) - (b.semester ?? 0) || a.name.localeCompare(b.name)
      ),
    ])
}

function Sheet({
  sheet,
  t,
  locale,
}: {
  sheet: ProgramSheet
  t: Awaited<ReturnType<typeof getI18n>>["t"]
  locale: Awaited<ReturnType<typeof getI18n>>["locale"]
}) {
  const { program, specialties, subjects, fees, requirements } = sheet
  const s = t.programSheet
  const specialtyName = new Map(specialties.map((item) => [item.id, item.name]))
  const verified = requirements?.data_status === "verified"

  return (
    <>
      <header className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
          <span className="rounded-full bg-ochre/12 px-2.5 py-1 text-ochre-strong dark:text-ochre">
            {t.programTypes[program.type]}
          </span>
          <span className="rounded-md bg-deep px-2 py-1 tracking-wide text-deep-foreground">
            {program.institution.code}
          </span>
        </div>
        <h1
          lang="fr"
          className="font-heading text-3xl font-semibold tracking-tight text-primary sm:text-4xl dark:text-foreground"
        >
          {program.name}
        </h1>
        <p className="text-muted-foreground">
          <span lang="fr">{program.institution.name}</span>
          {" · "}
          {program.field && (
            <>
              <span lang="fr">{program.field}</span>
              {" · "}
            </>
          )}
          {t.programs.years(program.duration_years)}
        </p>
        {program.description && (
          <p lang="fr" className="max-w-3xl leading-7">
            {program.description}
          </p>
        )}
        {program.career_outcomes && (
          <div className="max-w-3xl">
            <h2 className="text-sm font-semibold">{s.careers}</h2>
            <p lang="fr" className="mt-1 leading-7 text-muted-foreground">
              {program.career_outcomes}
            </p>
          </div>
        )}
        <div className="flex flex-wrap gap-3">
          <Button
            size="xl"
            nativeButton={false}
            render={
              <Link href={`/candidat/preinscription?formation=${program.id}`} />
            }
          >
            <FileText aria-hidden="true" />
            {s.apply}
          </Button>
          <Button
            size="xl"
            variant="outline"
            nativeButton={false}
            render={<Link href="/chat" />}
          >
            <MessagesSquare aria-hidden="true" />
            {s.askAssistant}
          </Button>
          <Button
            size="xl"
            variant="outline"
            nativeButton={false}
            render={<Link href="/#admission" />}
          >
            <ClipboardCheck aria-hidden="true" />
            {s.checkEligibility}
          </Button>
        </div>
      </header>

      <nav
        aria-label={s.nav}
        className="flex gap-2 overflow-x-auto border-b pb-3 text-sm font-semibold"
      >
        {[
          ["programme", s.programme],
          ["admission", s.admission],
          ["tarifs", s.fees],
        ].map(([id, label]) => (
          <a
            key={id}
            href={`#${id}`}
            className="rounded-full border px-3.5 py-1.5 whitespace-nowrap transition-colors hover:border-foreground/30 hover:bg-muted"
          >
            {label}
          </a>
        ))}
      </nav>

      <Section id="programme" icon={BookOpen} title={s.programme}>
        {specialties.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold">{s.specialties}</h3>
            <ul className="mt-3 grid gap-3 sm:grid-cols-2">
              {specialties.map((specialty) => (
                <li key={specialty.id} className="rounded-xl border p-4">
                  <p lang="fr" className="font-semibold">
                    {specialty.name}
                  </p>
                  {specialty.description && (
                    <p
                      lang="fr"
                      className="mt-1 text-sm leading-6 text-muted-foreground"
                    >
                      {specialty.description}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
        {subjects.length === 0 ? (
          <p className="text-muted-foreground">{s.noSubjects}</p>
        ) : (
          <div className="flex flex-col gap-5">
            <h3 className="text-sm font-semibold">{s.subjects}</h3>
            {byYear(subjects).map(([year, list]) => (
              <div key={year}>
                <h4 className="font-heading font-semibold">{s.year(year)}</h4>
                <ul className="mt-2 divide-y rounded-xl border">
                  {list.map((subject) => (
                    <li
                      key={subject.id}
                      className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-2.5 text-sm"
                    >
                      <span>
                        <span lang="fr">{subject.name}</span>
                        {subject.specialty_id &&
                          specialtyName.get(subject.specialty_id) && (
                            <span
                              lang="fr"
                              className="ms-2 rounded-full bg-secondary px-2 py-0.5 text-xs text-secondary-foreground"
                            >
                              {specialtyName.get(subject.specialty_id)}
                            </span>
                          )}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {[
                          subject.semester
                            ? s.semester(subject.semester)
                            : null,
                          subject.credits
                            ? s.credits(String(Number(subject.credits)))
                            : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section id="admission" icon={ClipboardCheck} title={s.admission}>
        {!verified || !requirements ? (
          <p className="text-muted-foreground">{t.programs.notPublished}</p>
        ) : (
          <>
            {requirements.bac_sections && (
              <div>
                <p className="mb-2 text-sm font-medium text-muted-foreground">
                  {t.programs.sections}
                </p>
                <ul className="flex flex-wrap gap-1.5">
                  {requirements.bac_sections.map((section) => (
                    <li
                      key={section}
                      className="rounded-full bg-secondary px-3 py-1 text-sm font-medium text-secondary-foreground"
                    >
                      {t.eligibility.bacSections[section] ?? section}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {requirements.min_bac_average && (
              <p className="font-medium">
                {t.programs.minAverage(requirements.min_bac_average)}
              </p>
            )}
            {requirements.prerequisites && (
              <p lang="fr" className="leading-7 text-muted-foreground">
                {requirements.prerequisites}
              </p>
            )}
            <SourceLine
              url={requirements.source_url}
              verifiedOn={requirements.verified_on}
              label={t.programs.source}
              verified={t.programs.verified}
              locale={locale}
            />
          </>
        )}
        {program.pathways.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold">{s.pathways}</h3>
            <ul className="mt-2 flex flex-col gap-2 text-sm">
              {program.pathways.map((pathway) => (
                <li key={pathway.program.id} className="rounded-xl border p-3">
                  <Link
                    href={`/formations/${pathway.program.id}`}
                    lang="fr"
                    className="font-semibold text-primary hover:underline"
                  >
                    {pathway.program.name}
                  </Link>
                  {pathway.conditions && (
                    <p lang="fr" className="mt-1 text-muted-foreground">
                      {pathway.conditions}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </Section>

      <Section id="tarifs" icon={Wallet} title={s.fees}>
        {fees.items.length === 0 ? (
          <p className="text-muted-foreground">{s.noFees}</p>
        ) : (
          <>
            <ul className="grid gap-4 md:grid-cols-2">
              {fees.items.map((fee) => (
                <li
                  key={`${fee.academic_year}-${fee.label}`}
                  className="flex flex-col gap-3 rounded-xl border p-5"
                >
                  <p className="text-xs font-semibold text-muted-foreground">
                    {s.feeYear(fee.academic_year)}
                  </p>
                  <p lang="fr" className="font-semibold">
                    {fee.label}
                  </p>
                  <p
                    dir="ltr"
                    className="font-heading text-2xl font-semibold text-primary dark:text-ochre"
                  >
                    {formatAmount(locale, fee.amount, fee.currency)}
                  </p>
                  {fee.payment_terms && (
                    <div>
                      <p className="text-xs font-semibold text-muted-foreground">
                        {s.paymentTerms}
                      </p>
                      <p lang="fr" className="mt-1 text-sm leading-6">
                        {fee.payment_terms}
                      </p>
                    </div>
                  )}
                  <SourceLine
                    url={fee.source_url}
                    verifiedOn={fee.verified_on}
                    label={t.programs.source}
                    verified={t.programs.verified}
                    locale={locale}
                  />
                </li>
              ))}
            </ul>
            <p className="text-xs text-muted-foreground">{s.feesNote}</p>
          </>
        )}
      </Section>
    </>
  )
}

// SA-86 — the sheet of one programme, from the public catalogue API.
export default async function ProgramSheetPage({ params }: Props) {
  const { id } = await params
  const [{ t, locale }, sheet] = await Promise.all([getI18n(), loadSheet(id)])
  if (sheet === "missing") notFound()

  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-4 py-10 sm:px-6 md:py-14">
        <Link
          href="/formations"
          className="group flex w-fit items-center gap-2 text-sm font-semibold text-muted-foreground transition-colors hover:text-foreground"
        >
          <ArrowLeft
            className="size-4 transition-transform group-hover:-translate-x-0.5 rtl:rotate-180"
            aria-hidden="true"
          />
          {t.programSheet.back}
        </Link>
        {sheet === "unavailable" ? (
          <p className="rounded-2xl border border-dashed p-8 text-center text-muted-foreground">
            {t.programSheet.unavailable}
          </p>
        ) : (
          <Sheet sheet={sheet} t={t} locale={locale} />
        )}
      </main>
      <SiteFooter />
    </div>
  )
}
