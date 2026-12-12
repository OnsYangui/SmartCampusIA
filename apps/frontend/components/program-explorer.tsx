"use client"

import { ArrowRight, ChevronDown, ExternalLink, Search, X } from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import Image from "next/image"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { useId, useState } from "react"

import { useI18n } from "@/components/i18n-provider"
import type { ProgramWithRequirements } from "@/lib/catalog"
import { formatDate } from "@/lib/i18n"
import { INSTITUTIONS } from "@/lib/institutions"
import { cn } from "@/lib/utils"

// Accent- and case-insensitive search ("genie" finds "Génie").
const fold = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()

const CHIP =
  "inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-sm font-medium transition-colors focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none aria-pressed:border-deep aria-pressed:bg-deep aria-pressed:text-white dark:aria-pressed:border-ochre dark:aria-pressed:bg-ochre dark:aria-pressed:text-deep hover:border-foreground/30"

function ProgramCard({ program }: { program: ProgramWithRequirements }) {
  const { locale, t } = useI18n()
  const [open, setOpen] = useState(false)
  const detailsId = useId()
  const institution = INSTITUTIONS.find(
    (item) => item.code === program.institution.code
  )
  const requirements = program.requirements
  const verified = requirements?.data_status === "verified"

  return (
    <motion.li
      layout
      initial={{ opacity: 0, scale: 0.97 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.97 }}
      transition={{ duration: 0.22 }}
      className="group flex flex-col rounded-2xl border bg-card shadow-[0_1px_0_rgb(15_36_64/4%)] transition-[border-color,box-shadow] duration-300 hover:border-ochre/50 hover:shadow-[0_22px_44px_-30px_rgb(10_35_66/55%)]"
    >
      <div className="flex flex-1 flex-col gap-4 p-6">
        <div className="flex items-start justify-between gap-3">
          <span className="rounded-full bg-ochre/12 px-2.5 py-1 text-xs font-semibold text-ochre-strong dark:text-ochre">
            {t.programTypes[program.type]}
          </span>
          {institution && (
            <span className="grid h-8 w-14 place-items-center rounded-md bg-white p-1 ring-1 ring-black/5">
              <Image
                src={institution.logo}
                alt={institution.label}
                width={56}
                height={30}
                className="h-auto max-h-6 w-auto"
              />
            </span>
          )}
        </div>
        <div>
          <h4
            lang="fr"
            className="font-heading text-lg leading-snug font-semibold"
          >
            {program.name}
          </h4>
          <p className="mt-1 text-sm text-muted-foreground">
            <span lang="fr">{program.field}</span>
            {program.field && ", "}
            {t.programs.years(program.duration_years)}
          </p>
        </div>
      </div>

      <div className="border-t">
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-expanded={open}
          aria-controls={detailsId}
          className="flex w-full items-center justify-between gap-2 px-6 py-3.5 text-sm font-semibold text-primary transition-colors hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none"
        >
          {open ? t.programs.hideDetails : t.programs.details}
          <ChevronDown
            className={cn(
              "size-4 transition-transform duration-300",
              open && "rotate-180"
            )}
            aria-hidden="true"
          />
        </button>
        <AnimatePresence initial={false}>
          {open && (
            <motion.div
              id={detailsId}
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.25, ease: "easeOut" }}
              className="overflow-hidden"
            >
              <div className="flex flex-col gap-3 px-6 pb-5 text-sm">
                {!verified ? (
                  <p className="text-muted-foreground">
                    {t.programs.notPublished}
                  </p>
                ) : (
                  <>
                    {requirements.bac_sections && (
                      <div>
                        <p className="mb-1.5 text-xs font-medium text-muted-foreground">
                          {t.programs.sections}
                        </p>
                        <ul className="flex flex-wrap gap-1.5">
                          {requirements.bac_sections.map((section) => (
                            <li
                              key={section}
                              className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground"
                            >
                              {t.eligibility.bacSections[section] ?? section}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {requirements.min_bac_average && (
                      <p>
                        {t.programs.minAverage(requirements.min_bac_average)}
                      </p>
                    )}
                    {requirements.prerequisites && (
                      <p lang="fr" className="leading-6 text-muted-foreground">
                        {requirements.prerequisites}
                      </p>
                    )}
                    {requirements.source_url && (
                      <p className="text-xs text-muted-foreground">
                        <a
                          href={requirements.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 font-medium text-primary underline underline-offset-2"
                        >
                          {t.programs.source}
                          <ExternalLink className="size-3" aria-hidden="true" />
                        </a>
                        {requirements.verified_on &&
                          `, ${t.programs.verified(formatDate(locale, requirements.verified_on))}`}
                      </p>
                    )}
                  </>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <Link
        href={`/formations/${program.id}`}
        className="flex items-center justify-between gap-2 border-t px-6 py-3.5 text-sm font-semibold text-primary transition-colors hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none"
      >
        {t.programs.sheet}
        <ArrowRight className="size-4 rtl:rotate-180" aria-hidden="true" />
      </Link>
    </motion.li>
  )
}

export function ProgramExplorer({
  catalog,
}: {
  catalog: ProgramWithRequirements[]
}) {
  const { t } = useI18n()
  const requested = useSearchParams().get("ecole")
  const [school, setSchool] = useState<string | null>(null)
  const [type, setType] = useState<string | null>(null)
  const [query, setQuery] = useState("")
  // A link such as /?ecole=IIT#formations preselects the school until the visitor picks another.
  const activeSchool =
    school ??
    (catalog.some((p) => p.institution.code === requested) ? requested : null)

  const schools = INSTITUTIONS.filter((item) =>
    catalog.some((p) => p.institution.code === item.code)
  )
  const types = [...new Set(catalog.map((p) => p.type))]
  const needle = fold(query.trim())
  const results = catalog.filter(
    (program) =>
      (!activeSchool || program.institution.code === activeSchool) &&
      (!type || program.type === type) &&
      (!needle ||
        fold(
          `${program.name} ${program.field ?? ""} ${t.programTypes[program.type]}`
        ).includes(needle))
  )
  const filtered = Boolean(activeSchool || type || needle)

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-5 rounded-2xl border bg-card p-4 sm:p-5">
        <div className="relative">
          <label htmlFor="program-search" className="sr-only">
            {t.programs.search}
          </label>
          <Search
            className="pointer-events-none absolute start-3.5 top-1/2 size-4.5 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            id="program-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t.programs.searchPlaceholder}
            className="h-12 w-full rounded-xl border border-input bg-background ps-11 pe-4 text-[15px] outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/25"
          />
        </div>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div
            role="group"
            aria-label={t.programs.institution}
            className="flex flex-wrap gap-2"
          >
            <button
              type="button"
              aria-pressed={!activeSchool}
              onClick={() => setSchool("")}
              className={CHIP}
            >
              {t.programs.all}
            </button>
            {schools.map((item) => (
              <button
                key={item.code}
                type="button"
                aria-pressed={activeSchool === item.code}
                onClick={() => setSchool(item.code)}
                className={CHIP}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div
            role="group"
            aria-label={t.programs.type}
            className="flex flex-wrap gap-2"
          >
            {types.map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={type === item}
                onClick={() =>
                  setType((current) => (current === item ? null : item))
                }
                className={CHIP}
              >
                {t.programTypes[item]}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between gap-4 text-sm text-muted-foreground">
        <p aria-live="polite">{t.programs.results(results.length)}</p>
        {filtered && (
          <button
            type="button"
            onClick={() => {
              setSchool("")
              setType(null)
              setQuery("")
            }}
            className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
          >
            <X className="size-3.5" aria-hidden="true" />
            {t.programs.reset}
          </button>
        )}
      </div>

      {results.length === 0 ? (
        <p className="rounded-2xl border border-dashed p-10 text-center text-muted-foreground">
          {t.programs.empty}
        </p>
      ) : (
        <motion.ul
          layout
          className="grid items-start gap-5 md:grid-cols-2 lg:grid-cols-3"
        >
          <AnimatePresence mode="popLayout">
            {results.map((program) => (
              <ProgramCard key={program.id} program={program} />
            ))}
          </AnimatePresence>
        </motion.ul>
      )}
      {t.programs.publishedIn && (
        <p className="text-xs text-muted-foreground">
          {t.programs.publishedIn}
        </p>
      )}
    </div>
  )
}
