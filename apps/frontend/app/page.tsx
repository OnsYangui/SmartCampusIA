import {
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  Languages,
  MessagesSquare,
  Plus,
  UserRound,
} from "lucide-react"
import type { Metadata } from "next"
import Image from "next/image"
import Link from "next/link"

import { FeatureShowcase } from "@/components/feature-showcase"
import { HomeHeroBackdrop } from "@/components/home-hero-backdrop"
import { Reveal, RevealItem, RevealList } from "@/components/motion"
import { ProgramExplorer } from "@/components/program-explorer"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { getCatalog } from "@/lib/catalog"
import type { Messages } from "@/lib/i18n"
import { getI18n } from "@/lib/i18n/server"
import {
  HIGHLIGHT_SOURCES,
  INSTITUTIONS,
  type Institution,
} from "@/lib/institutions"
import { cn } from "@/lib/utils"

export const metadata: Metadata = {
  title: { absolute: "Accueil | Groupe NAU" },
  description:
    "Découvrez les formations, les conditions d’admission et l’assistant d’orientation du Groupe NAU à Sfax.",
}

// Programs and admission conditions are read from the API at request time.
export const dynamic = "force-dynamic"

const TRUST_ICONS = [BadgeCheck, Languages, UserRound]

function SectionHeading({
  id,
  title,
  text,
  inverted = false,
}: {
  id: string
  title: string
  text?: string
  inverted?: boolean
}) {
  return (
    <Reveal className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
      <div>
        <span
          aria-hidden="true"
          className="mb-5 block h-1 w-12 rounded-full bg-ochre"
        />
        <h2
          id={id}
          className="font-heading text-3xl font-semibold tracking-tight text-balance sm:text-4xl"
        >
          {title}
        </h2>
      </div>
      {text && (
        <p
          className={cn(
            "max-w-xl leading-7",
            inverted ? "text-white/70" : "text-muted-foreground"
          )}
        >
          {text}
        </p>
      )}
    </Reveal>
  )
}

function LogoPlate({
  institution,
  className,
}: {
  institution: Institution
  className?: string
}) {
  return (
    <span
      className={cn(
        "grid place-items-center rounded-xl bg-white p-2.5 shadow-sm ring-1 ring-black/5",
        className
      )}
    >
      <Image
        src={institution.logo}
        alt={`Logo ${institution.label}`}
        width={140}
        height={74}
        className="h-11 w-auto object-contain"
      />
    </span>
  )
}

function InstitutionCard({
  institution,
  t,
  onPlatform,
}: {
  institution: Institution
  t: Messages
  onPlatform: boolean
}) {
  const copy = t.institutions[institution.code]
  const links = (
    <div className="flex flex-wrap gap-2">
      {onPlatform && (
        <Button
          variant="gold"
          size="lg"
          className="px-4"
          nativeButton={false}
          render={<Link href={`/?ecole=${institution.code}#formations`} />}
        >
          {t.group.seePrograms}
          <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
        </Button>
      )}
      <Button
        variant="on-dark"
        size="lg"
        className="px-4"
        nativeButton={false}
        render={
          <a
            href={institution.website}
            target="_blank"
            rel="noopener noreferrer"
          />
        }
      >
        {t.group.website}
        <ArrowUpRight className="rtl:-scale-x-100" aria-hidden="true" />
      </Button>
    </div>
  )

  if (institution.photo) {
    return (
      <RevealItem
        id={institution.code.toLowerCase()}
        className="group relative isolate flex min-h-[26rem] scroll-mt-28 flex-col justify-end overflow-hidden rounded-3xl ring-1 ring-white/10 transition-[box-shadow,translate] duration-500 hover:-translate-y-1 hover:shadow-[0_30px_60px_-30px_rgb(0_0_0/80%)] hover:ring-ochre/50 lg:col-span-3"
      >
        <Image
          src={institution.photo}
          alt=""
          fill
          sizes="(min-width: 1024px) 600px, 100vw"
          className="-z-20 object-cover transition-transform duration-700 ease-out group-hover:scale-105"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 -z-10 bg-gradient-to-t from-deep via-deep/80 to-deep/5"
        />
        <LogoPlate
          institution={institution}
          className="absolute start-6 top-6 h-16"
        />
        {onPlatform && (
          <span className="absolute end-6 top-6 rounded-full bg-ochre px-3 py-1 text-xs font-semibold text-deep">
            {t.group.onPlatform}
          </span>
        )}
        <div className="flex flex-col gap-3 p-6 sm:p-8">
          <h3 className="font-heading text-2xl leading-tight font-semibold">
            {copy.name}
          </h3>
          <p className="max-w-lg text-sm leading-6 text-white/80">
            {copy.summary}
          </p>
          <div className="mt-2">{links}</div>
        </div>
      </RevealItem>
    )
  }

  return (
    <RevealItem
      id={institution.code.toLowerCase()}
      className="flex scroll-mt-28 flex-col gap-5 rounded-3xl bg-white/[0.04] p-6 ring-1 ring-white/10 transition-[background-color,box-shadow] duration-300 hover:bg-white/[0.07] hover:ring-ochre/40 sm:flex-row sm:items-start sm:p-7 lg:col-span-3"
    >
      <LogoPlate institution={institution} className="w-28 shrink-0" />
      <div className="flex flex-col gap-3">
        <h3 className="font-heading text-xl leading-tight font-semibold">
          {copy.name}
        </h3>
        <p className="text-sm leading-6 text-white/70">{copy.summary}</p>
        <div className="mt-1">{links}</div>
      </div>
    </RevealItem>
  )
}

export default async function HomePage() {
  const [{ t }, catalog] = await Promise.all([getI18n(), getCatalog()])
  const schoolsOnPlatform = new Set(
    catalog?.map((program) => program.institution.code)
  )

  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />

      <main className="flex-1">
        {/* Hero over the NAU campus building (photo from iit.tn). */}
        <section className="relative isolate overflow-hidden bg-deep text-white">
          <HomeHeroBackdrop alt={t.hero.imageAlt} />
          <div
            aria-hidden="true"
            className="absolute inset-0 -z-10 bg-[linear-gradient(90deg,rgb(10_35_66/96%)_0%,rgb(10_35_66/85%)_42%,rgb(10_35_66/35%)_100%)] rtl:-scale-x-100"
          />
          <div className="mx-auto w-full max-w-7xl px-4 pt-16 pb-14 sm:px-6 md:pt-24 md:pb-20">
            <div className="flex max-w-2xl flex-col gap-6">
              <Reveal>
                <p className="inline-flex items-center gap-2 rounded-full border border-ochre/50 bg-ochre/15 px-3.5 py-1.5 text-sm font-medium text-ochre">
                  <MessagesSquare className="size-4" aria-hidden="true" />
                  {t.hero.badge}
                </p>
              </Reveal>
              <Reveal delay={0.08}>
                <h1 className="font-heading text-4xl leading-[1.08] font-bold tracking-tight text-balance sm:text-5xl lg:text-6xl">
                  {t.hero.titleLead}
                  <span className="text-ochre">{t.hero.titleAccent}</span>
                </h1>
              </Reveal>
              <Reveal delay={0.16}>
                <p className="max-w-xl text-lg leading-8 text-white/80">
                  {t.hero.text}
                </p>
              </Reveal>
              <Reveal delay={0.24} className="flex flex-wrap gap-3">
                <Button
                  variant="gold"
                  size="xl"
                  nativeButton={false}
                  render={<Link href="/chat" />}
                >
                  <MessagesSquare aria-hidden="true" />
                  {t.hero.ctaChat}
                </Button>
                <Button
                  variant="on-dark"
                  size="xl"
                  nativeButton={false}
                  render={<Link href="/#formations" />}
                >
                  {t.hero.ctaPrograms}
                  <ArrowRight
                    aria-hidden="true"
                    className="transition-transform group-hover/button:translate-x-0.5 rtl:rotate-180 rtl:group-hover/button:-translate-x-0.5"
                  />
                </Button>
              </Reveal>
            </div>

            <RevealList className="mt-14 grid gap-5 border-t border-white/15 pt-8 sm:grid-cols-3">
              {t.hero.trust.map((item, index) => {
                const Icon = TRUST_ICONS[index]
                return (
                  <RevealItem
                    key={item.title}
                    className="flex items-center gap-3"
                  >
                    <span className="grid size-11 shrink-0 place-items-center rounded-full bg-white/10 text-ochre ring-1 ring-white/15">
                      <Icon className="size-5" aria-hidden="true" />
                    </span>
                    <span>
                      <span className="block font-semibold">{item.title}</span>
                      <span className="block text-sm text-white/70">
                        {item.text}
                      </span>
                    </span>
                  </RevealItem>
                )
              })}
            </RevealList>
          </div>
        </section>

        <section
          id="etablissements"
          aria-labelledby="etablissements-title"
          className="scroll-mt-20 bg-deep py-16 text-white md:py-24"
        >
          <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
            <SectionHeading
              id="etablissements-title"
              title={t.group.title}
              text={t.group.text}
              inverted
            />
            <RevealList className="mt-12 grid gap-5 lg:grid-cols-6">
              {INSTITUTIONS.map((institution) => (
                <InstitutionCard
                  key={institution.code}
                  institution={institution}
                  t={t}
                  onPlatform={schoolsOnPlatform.has(institution.code)}
                />
              ))}
            </RevealList>

            <div className="mt-12 grid gap-6 border-t border-white/10 pt-10 lg:grid-cols-[12rem_1fr]">
              <h3 className="font-heading text-lg font-semibold text-ochre">
                {t.highlights.title}
              </h3>
              <ul className="grid gap-6 md:grid-cols-3">
                {t.highlights.items.map((text, index) => (
                  <li
                    key={text}
                    className="flex gap-3 text-sm leading-6 text-white/80"
                  >
                    <BadgeCheck
                      className="mt-0.5 size-5 shrink-0 text-ochre"
                      aria-hidden="true"
                    />
                    <span>
                      {text}{" "}
                      <a
                        href={HIGHLIGHT_SOURCES[index]}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-medium text-white underline underline-offset-2 hover:text-ochre"
                      >
                        {t.highlights.source}
                      </a>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <p className="mt-8 text-xs text-white/50">
              <a
                href="https://nau.tn/nau-group/"
                target="_blank"
                rel="noopener noreferrer"
                className="hover:text-white hover:underline"
              >
                {t.group.source}
              </a>
            </p>
          </div>
        </section>

        <section
          id="fonctionnalites"
          aria-labelledby="fonctionnalites-title"
          className="scroll-mt-20 py-16 md:py-24"
        >
          <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
            <SectionHeading
              id="fonctionnalites-title"
              title={t.features.title}
              text={t.features.text}
            />
            <Reveal className="mt-12">
              <FeatureShowcase />
            </Reveal>
          </div>
        </section>

        <section
          id="formations"
          aria-labelledby="formations-title"
          className="scroll-mt-20 border-y bg-muted/50 py-16 md:py-24"
        >
          <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
            <SectionHeading
              id="formations-title"
              title={t.programs.title}
              text={t.programs.text}
            />
            <div className="mt-12">
              {catalog ? (
                <ProgramExplorer catalog={catalog} />
              ) : (
                <p className="rounded-2xl border border-dashed p-8 text-center text-muted-foreground">
                  {t.programs.unavailable}
                </p>
              )}
            </div>
          </div>
        </section>

        <section
          id="admission"
          aria-labelledby="admission-title"
          className="scroll-mt-20 py-16 md:py-24"
        >
          <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
            <SectionHeading
              id="admission-title"
              title={t.wizard.title}
              text={t.wizard.text}
            />
            <Reveal className="mt-12 rounded-3xl border bg-card p-6 shadow-[0_24px_56px_-42px_rgb(10_35_66/55%)] sm:p-8">
              <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
                <div>
                  <p className="text-sm font-medium text-ochre-strong">
                    Parcours personnalisé
                  </p>
                  <h3 className="mt-1 font-heading text-2xl font-semibold">
                    {t.wizard.title}
                  </h3>
                  <p className="mt-2 max-w-2xl leading-7 text-muted-foreground">
                    {t.wizard.text}
                  </p>
                </div>
                <Button
                  variant="gold"
                  size="xl"
                  className="shrink-0"
                  nativeButton={false}
                  render={<Link href="/orientation#parcours" />}
                >
                  Commencer mon parcours
                  <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
                </Button>
              </div>
            </Reveal>
            <div className="mt-12">
              <h3 className="font-heading text-lg font-semibold">
                {t.admission.title}
              </h3>
              <ol className="mt-5 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
                {t.admission.steps.map((step, index) => (
                  <li
                    key={step.title}
                    className="flex gap-4 border-t-2 border-ochre/60 pt-4"
                  >
                    <span
                      className="font-heading text-2xl font-semibold text-ochre"
                      aria-hidden="true"
                    >
                      {index + 1}
                    </span>
                    <span>
                      <span className="block font-heading font-semibold">
                        {step.title}
                      </span>
                      <span className="mt-1 block text-sm leading-6 text-muted-foreground">
                        {step.text}
                      </span>
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        <section
          id="faq"
          aria-labelledby="faq-title"
          className="scroll-mt-20 border-t bg-card py-16 md:py-24"
        >
          <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 sm:px-6 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-16">
            <Reveal className="flex flex-col items-start gap-6">
              <span
                aria-hidden="true"
                className="block h-1 w-12 rounded-full bg-ochre"
              />
              <h2
                id="faq-title"
                className="font-heading text-3xl font-semibold tracking-tight sm:text-4xl"
              >
                {t.faq.title}
              </h2>
              <Button
                variant="gold"
                size="xl"
                nativeButton={false}
                render={<Link href="/chat" />}
              >
                <MessagesSquare aria-hidden="true" />
                {t.hero.ctaChat}
              </Button>
            </Reveal>
            <Reveal delay={0.1}>
              <div className="divide-y rounded-2xl border bg-background">
                {t.faq.items.map((item) => (
                  <details key={item.q} className="group px-5 sm:px-6">
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-5 font-heading text-[17px] font-semibold marker:hidden focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none [&::-webkit-details-marker]:hidden">
                      {item.q}
                      <Plus
                        className="size-5 shrink-0 text-ochre transition-transform duration-300 group-open:rotate-45"
                        aria-hidden="true"
                      />
                    </summary>
                    <div className="pb-5 leading-7 text-muted-foreground">
                      <p>{item.a}</p>
                      {item.link && (
                        <a
                          href={item.link.href}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-2 inline-flex items-center gap-1 font-medium text-primary underline underline-offset-2"
                        >
                          {item.link.label}
                          <ArrowUpRight
                            className="size-4 rtl:-scale-x-100"
                            aria-hidden="true"
                          />
                        </a>
                      )}
                    </div>
                  </details>
                ))}
              </div>
            </Reveal>
          </div>
        </section>
      </main>

      <SiteFooter />
    </div>
  )
}
