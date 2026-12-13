"use client"

import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Briefcase,
  Check,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  CircleMinus,
  Cpu,
  ExternalLink,
  GraduationCap,
  Landmark,
  MessagesSquare,
  RotateCcw,
  School,
  Sigma,
  Wrench,
} from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import Image from "next/image"
import { useState } from "react"

import { useChat } from "@/components/chat/chat-provider"
import { useI18n } from "@/components/i18n-provider"
import { Button } from "@/components/ui/button"
import {
  BAC_SECTIONS,
  type Eligibility,
  type ProgramWithRequirements,
} from "@/lib/catalog"
import { API_BASE } from "@/lib/config"
import { formatDate, getMessages, type Messages } from "@/lib/i18n"
import { INSTITUTIONS } from "@/lib/institutions"
import { cn } from "@/lib/utils"

type Level = "bac" | "prepa" | "licence"
type Interest = "computing" | "engineering" | "business" | "sciences"
type Profile = {
  level: Level | null
  section: string
  average: string
  averageUnknown: boolean
  diploma: string
  interests: Interest[]
  school: string | null
  goal: string
}

// Entry level of each programme type, from the published prerequisites: the preparatory cycle
// and the licences take bac holders; the engineering cycle takes preparatory-cycle or licence
// graduates (IIT admission criteria DC-SC-17).
const ENTRY: Record<Level, ProgramWithRequirements["type"][]> = {
  bac: ["prepa", "licence", "autre"],
  prepa: ["ingenieur", "autre"],
  licence: ["ingenieur", "autre"],
}

// Recommendation only (never eligibility): an interest matches the words of a programme's
// published name and field.
const INTEREST_WORDS: Record<Interest, string[]> = {
  computing: ["informatique", "logiciel", "numerique", "donnees", "reseau"],
  engineering: ["ingenieur", "genie", "technolog", "industriel"],
  business: [
    "gestion",
    "commerce",
    "management",
    "business",
    "finance",
    "marketing",
  ],
  sciences: ["mathemat", "physique", "sciences"],
}

const LEVEL_ICONS = { bac: School, prepa: Sigma, licence: GraduationCap }
const INTEREST_ICONS = {
  computing: Cpu,
  engineering: Wrench,
  business: Briefcase,
  sciences: BookOpen,
}

const fold = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()

type Result =
  | { kind: "answer"; eligibility: Eligibility }
  | { kind: "error" }
  | { kind: "no_average" }
type Verdict = keyof Messages["wizard"]["status"]
// Something the visitor can still add (SA-87); `step` is the panel that collects it.
type Gap = { key: keyof Messages["wizard"]["missing"]; step: number | null }

/** The label shown for a check: the backend decides, this only names its answer. */
function verdict(check: Result): Verdict {
  if (check.kind !== "answer") return check.kind
  const { status, data_status } = check.eligibility
  if (status === "undetermined")
    return data_status === "unavailable" ? "insufficient" : "to_check"
  return status
}

const TONE: Record<
  Verdict,
  { box: string; icon: typeof CircleCheck; color: string }
> = {
  eligible: {
    box: "border-success/40 bg-success/8",
    icon: CircleCheck,
    color: "text-success",
  },
  not_eligible: {
    box: "border-destructive/40 bg-destructive/8",
    icon: CircleAlert,
    color: "text-destructive",
  },
  to_check: {
    box: "border-ochre/50 bg-ochre/10",
    icon: CircleHelp,
    color: "text-ochre-strong dark:text-ochre",
  },
  insufficient: {
    box: "border-border bg-muted/60",
    icon: CircleMinus,
    color: "text-muted-foreground",
  },
  no_average: {
    box: "border-border bg-muted/60",
    icon: CircleMinus,
    color: "text-muted-foreground",
  },
  error: {
    box: "border-destructive/40 bg-destructive/8",
    icon: CircleAlert,
    color: "text-destructive",
  },
}

type Recommendation = {
  program: ProgramWithRequirements
  interests: Interest[]
}

function recommend(
  catalog: ProgramWithRequirements[],
  profile: Profile
): Recommendation[] {
  if (!profile.level) return []
  return catalog
    .filter((program) => ENTRY[profile.level!].includes(program.type))
    .filter(
      (program) =>
        !profile.school || program.institution.code === profile.school
    )
    .map((program) => {
      const words = fold(`${program.name} ${program.field ?? ""}`)
      const interests = profile.interests.filter((interest) =>
        INTEREST_WORDS[interest].some((word) => words.includes(word))
      )
      return { program, interests }
    })
    .sort((a, b) => b.interests.length - a.interests.length)
}

const CARD =
  "relative flex w-full items-start gap-4 rounded-2xl border bg-background p-4 text-start transition-[border-color,background-color,box-shadow] duration-200 hover:border-ochre/60 focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none aria-pressed:border-deep aria-pressed:bg-deep/[0.04] aria-pressed:shadow-[0_0_0_1px_var(--color-deep)] dark:aria-pressed:border-ochre dark:aria-pressed:shadow-[0_0_0_1px_var(--color-ochre)] sm:p-5"
const FIELD =
  "h-11 w-full rounded-lg border border-input bg-background px-3 text-[15px] outline-none transition-colors focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/25 aria-invalid:border-destructive"

function Choice({
  selected,
  onClick,
  icon: Icon,
  title,
  text,
  multiple = false,
}: {
  selected: boolean
  onClick: () => void
  icon: typeof School
  title: string
  text?: string
  multiple?: boolean
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={CARD}
    >
      <span
        className={cn(
          "grid size-11 shrink-0 place-items-center rounded-xl transition-colors",
          selected ? "bg-deep text-ochre" : "bg-secondary text-primary"
        )}
      >
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <span className="flex flex-1 flex-col gap-1 pe-6">
        <span className="font-heading font-semibold">{title}</span>
        {text && (
          <span className="text-sm leading-5 text-muted-foreground">
            {text}
          </span>
        )}
      </span>
      <span
        aria-hidden="true"
        className={cn(
          "absolute end-4 top-4 grid size-5 place-items-center border transition-colors",
          multiple ? "rounded-md" : "rounded-full",
          selected
            ? "border-deep bg-deep text-white dark:border-ochre dark:bg-ochre dark:text-deep"
            : "border-input"
        )}
      >
        {selected && <Check className="size-3.5" strokeWidth={3} />}
      </span>
    </button>
  )
}

function ResultCard({
  item,
  check,
  profile,
}: {
  item: Recommendation
  check: Result
  profile: Profile
}) {
  const { locale, t: all } = useI18n()
  const t = all.wizard
  const { program, interests } = item
  const institution = INSTITUTIONS.find(
    (entry) => entry.code === program.institution.code
  )
  const label = verdict(check)
  const tone = TONE[label]
  const eligibility = check.kind === "answer" ? check.eligibility : null
  const source = eligibility?.source_url ?? program.requirements?.source_url

  return (
    <motion.li
      layout
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      className="overflow-hidden rounded-2xl border bg-card"
    >
      <div className="flex flex-wrap items-center gap-4 border-b p-5 sm:p-6">
        {institution && (
          <span className="grid h-11 w-20 shrink-0 place-items-center rounded-lg bg-white p-1.5 ring-1 ring-black/5">
            <Image
              src={institution.logo}
              alt={institution.label}
              width={80}
              height={42}
              className="h-auto max-h-8 w-auto"
            />
          </span>
        )}
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold text-ochre-strong dark:text-ochre">
            {all.programTypes[program.type]},{" "}
            {all.programs.years(program.duration_years)}
          </p>
          <h4
            lang="fr"
            className="mt-0.5 font-heading text-lg leading-snug font-semibold"
          >
            {program.name}
          </h4>
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm font-semibold",
            tone.box
          )}
        >
          <tone.icon className={cn("size-4", tone.color)} aria-hidden="true" />
          {t.status[label]}
        </span>
      </div>

      <div className="grid divide-y md:grid-cols-3 md:divide-x md:divide-y-0 rtl:md:divide-x-reverse">
        <section className="flex flex-col gap-2.5 p-5 sm:p-6">
          <h5 className="text-sm font-semibold">{t.whyTitle}</h5>
          <ul className="flex flex-col gap-2 text-sm text-muted-foreground">
            <li className="flex gap-2">
              <Check
                className="mt-0.5 size-4 shrink-0 text-ochre"
                aria-hidden="true"
              />
              {t.whyLevel}
            </li>
            {interests.length > 0 && (
              <li className="flex gap-2">
                <Check
                  className="mt-0.5 size-4 shrink-0 text-ochre"
                  aria-hidden="true"
                />
                {t.whyInterest(
                  interests.map((interest) => t.interests[interest]).join(", ")
                )}
              </li>
            )}
            {profile.school && (
              <li className="flex gap-2">
                <Check
                  className="mt-0.5 size-4 shrink-0 text-ochre"
                  aria-hidden="true"
                />
                {t.whySchool}
              </li>
            )}
            {profile.goal.trim() && (
              <li className="flex gap-2">
                <Check
                  className="mt-0.5 size-4 shrink-0 text-ochre"
                  aria-hidden="true"
                />
                {t.whyGoal(profile.goal.trim())}
              </li>
            )}
          </ul>
        </section>

        <section className="flex flex-col gap-2.5 p-5 sm:p-6">
          <h5 className="text-sm font-semibold">{t.conditionsTitle}</h5>
          <p className="text-sm leading-6">{t.statusText[label]}</p>
          {eligibility && (
            <ul className="flex flex-col gap-2 text-sm">
              {eligibility.checks.map((item) => (
                <li key={item.criterion} className="flex gap-2">
                  {item.met ? (
                    <CircleCheck
                      className="mt-0.5 size-4 shrink-0 text-success"
                      aria-hidden="true"
                    />
                  ) : (
                    <CircleAlert
                      className="mt-0.5 size-4 shrink-0 text-destructive"
                      aria-hidden="true"
                    />
                  )}
                  {t.checks[item.criterion][item.met ? "met" : "unmet"]}
                </li>
              ))}
              {eligibility.data_status === "verified" &&
                eligibility.unverified_criteria.map((criterion) => (
                  <li
                    key={criterion}
                    className="flex gap-2 text-muted-foreground"
                  >
                    <CircleHelp
                      className="mt-0.5 size-4 shrink-0 text-ochre"
                      aria-hidden="true"
                    />
                    <span>
                      {t.unverified[criterion]}
                      {criterion === "prerequisites" &&
                        eligibility.prerequisites && (
                          <span
                            lang="fr"
                            className="mt-1 line-clamp-4 border-s-2 border-ochre/50 ps-3 text-foreground/80"
                          >
                            {eligibility.prerequisites}
                          </span>
                        )}
                    </span>
                  </li>
                ))}
            </ul>
          )}
          {source && (
            <a
              href={source}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-auto inline-flex items-center gap-1 text-sm font-medium text-primary underline underline-offset-2"
            >
              {t.nextSource}
              <ExternalLink className="size-3.5" aria-hidden="true" />
            </a>
          )}
          {eligibility?.verified_on && (
            <p className="text-xs text-muted-foreground">
              {all.programs.verified(
                formatDate(locale, eligibility.verified_on)
              )}
            </p>
          )}
        </section>

        <section className="flex flex-col gap-2.5 bg-muted/40 p-5 sm:p-6">
          <h5 className="flex items-center gap-2 text-sm font-semibold">
            <Landmark className="size-4 text-primary" aria-hidden="true" />
            {t.decisionTitle}
          </h5>
          <p className="text-sm leading-6 text-muted-foreground">
            {t.decisionText}
          </p>
          {institution && (
            <a
              href={institution.website}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-auto inline-flex items-center gap-1 text-sm font-medium text-primary underline underline-offset-2"
            >
              {t.nextSchool}
              <ExternalLink className="size-3.5" aria-hidden="true" />
            </a>
          )}
        </section>
      </div>
    </motion.li>
  )
}

/** The context handed to the assistant, in French: the language the assistant is built for. */
function contextMessage(
  profile: Profile,
  results: Recommendation[],
  checks: Record<string, Result>
) {
  const fr = getMessages("fr")
  const t = fr.wizard
  const lines = [
    "Bonjour, j'ai utilisé l'outil d'orientation. Voici mon profil :",
    `- Niveau : ${profile.level ? t.levels[profile.level].title : "non précisé"}`,
    `- Bac : section ${profile.section}, moyenne ${profile.averageUnknown ? "pas encore connue" : `${profile.average}/20`}`,
  ]
  if (profile.level !== "bac" && profile.diploma.trim())
    lines.push(`- Diplôme : ${profile.diploma.trim()}`)
  if (profile.interests.length)
    lines.push(
      `- Intérêts : ${profile.interests.map((i) => t.interests[i]).join(", ")}`
    )
  lines.push(`- Établissement souhaité : ${profile.school ?? t.anySchool}`)
  if (profile.goal.trim()) lines.push(`- Objectif : ${profile.goal.trim()}`)
  if (results.length) {
    lines.push("Formations proposées et conditions publiées :")
    for (const { program } of results) {
      lines.push(
        `- ${program.name} (${program.institution.code}) : ${t.status[verdict(checks[program.id])]}`
      )
    }
  }
  lines.push("Pouvez-vous m'expliquer ces résultats et les prochaines étapes ?")
  return lines.join("\n")
}

const EMPTY: Profile = {
  level: null,
  section: BAC_SECTIONS[0],
  average: "",
  averageUnknown: false,
  diploma: "",
  interests: [],
  school: null,
  goal: "",
}

export function OrientationWizard({
  catalog,
}: {
  catalog: ProgramWithRequirements[]
}) {
  const { locale, t: all } = useI18n()
  const t = all.wizard
  const { openWithDraft } = useChat()
  const slide = locale === "ar" ? -24 : 24
  const [step, setStep] = useState(0)
  const [direction, setDirection] = useState(1)
  const [profile, setProfile] = useState<Profile>(EMPTY)
  const [checks, setChecks] = useState<Record<string, Result>>({})
  const [loading, setLoading] = useState(false)

  const update = (values: Partial<Profile>) =>
    setProfile((current) => ({ ...current, ...values }))
  const averageValue = Number(profile.average.replace(",", "."))
  const averageValid =
    profile.averageUnknown ||
    (profile.average.trim() !== "" && averageValue >= 0 && averageValue <= 20)
  const schools = INSTITUTIONS.filter((item) =>
    catalog.some((p) => p.institution.code === item.code)
  )
  const results = recommend(catalog, profile)
  const total = t.steps.length

  const canContinue =
    [profile.level !== null, averageValid, profile.interests.length > 0, true][
      step
    ] ?? false

  function go(next: number) {
    setDirection(next > step ? 1 : -1)
    setStep(next)
  }

  // Each programme is checked by the backend endpoint; nothing here decides eligibility.
  async function showResults() {
    go(total - 1)
    setLoading(true)
    const entries = await Promise.all(
      recommend(catalog, profile).map(
        async ({ program }): Promise<[string, Result]> => {
          if (profile.averageUnknown)
            return [program.id, { kind: "no_average" }]
          const query = new URLSearchParams({
            bac_section: profile.section,
            bac_average: averageValue.toFixed(2),
          })
          try {
            const response = await fetch(
              `${API_BASE}/programs/${program.id}/eligibility?${query}`
            )
            if (!response.ok) throw new Error(String(response.status))
            return [
              program.id,
              { kind: "answer", eligibility: await response.json() },
            ]
          } catch {
            return [program.id, { kind: "error" }]
          }
        }
      )
    )
    setChecks(Object.fromEntries(entries))
    setLoading(false)
  }

  // What the visitor could still add to sharpen the recommendation.
  const needsPrerequisites = results.some(({ program }) => {
    const check = checks[program.id]
    return (
      check?.kind === "answer" &&
      check.eligibility.unverified_criteria.includes("prerequisites")
    )
  })
  const candidates: (Gap | null)[] = [
    profile.averageUnknown ? { key: "average", step: 1 } : null,
    profile.level !== "bac" && !profile.diploma.trim()
      ? { key: "diploma", step: 1 }
      : null,
    !profile.goal.trim() ? { key: "goal", step: 2 } : null,
    needsPrerequisites ? { key: "prerequisites", step: null } : null,
  ]
  const gaps = candidates.filter((gap): gap is Gap => gap !== null)

  const panels = [
    <fieldset key="level" className="flex flex-col gap-4">
      <legend className="mb-4 font-heading text-xl font-semibold sm:text-2xl">
        {t.levelTitle}
      </legend>
      <div className="grid gap-3 md:grid-cols-3">
        {(Object.keys(t.levels) as Level[]).map((level) => (
          <Choice
            key={level}
            selected={profile.level === level}
            onClick={() => update({ level })}
            icon={LEVEL_ICONS[level]}
            title={t.levels[level].title}
            text={t.levels[level].text}
          />
        ))}
      </div>
      <p className="text-xs text-muted-foreground">{t.levelSource}</p>
    </fieldset>,

    <fieldset key="diploma" className="flex flex-col gap-5">
      <legend className="mb-1 font-heading text-xl font-semibold sm:text-2xl">
        {t.diplomaTitle}
      </legend>
      <p className="-mt-2 text-sm text-muted-foreground">{t.diplomaText}</p>
      <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="wizard-section" className="text-sm font-medium">
            {all.eligibility.section}
          </label>
          <select
            id="wizard-section"
            value={profile.section}
            onChange={(event) => update({ section: event.target.value })}
            className={FIELD}
          >
            {BAC_SECTIONS.map((section) => (
              <option key={section} value={section}>
                {all.eligibility.bacSections[section] ?? section}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="wizard-average" className="text-sm font-medium">
            {all.eligibility.average}
          </label>
          <input
            id="wizard-average"
            inputMode="decimal"
            dir="ltr"
            placeholder="14,25"
            disabled={profile.averageUnknown}
            value={profile.averageUnknown ? "" : profile.average}
            onChange={(event) => update({ average: event.target.value })}
            aria-invalid={
              !averageValid && profile.average !== "" ? true : undefined
            }
            aria-describedby="wizard-average-help"
            className={cn(FIELD, "disabled:opacity-50 rtl:text-end")}
          />
        </div>
      </div>
      <p
        id="wizard-average-help"
        className={cn(
          "-mt-3 text-xs",
          !averageValid && profile.average !== ""
            ? "text-destructive"
            : "text-muted-foreground"
        )}
      >
        {!averageValid && profile.average !== ""
          ? t.averageInvalid
          : all.eligibility.averageHelp}
      </p>
      <label className="flex items-center gap-2.5 text-sm">
        <input
          type="checkbox"
          checked={profile.averageUnknown}
          onChange={(event) => update({ averageUnknown: event.target.checked })}
          className="size-4 accent-[var(--color-deep)] dark:accent-[var(--color-ochre)]"
        />
        {t.averageUnknown}
      </label>
      {profile.level !== "bac" && (
        <div className="flex flex-col gap-1.5">
          <label htmlFor="wizard-diploma" className="text-sm font-medium">
            {t.diploma}
          </label>
          <input
            id="wizard-diploma"
            value={profile.diploma}
            maxLength={200}
            onChange={(event) => update({ diploma: event.target.value })}
            placeholder={t.diplomaPlaceholder}
            className={FIELD}
          />
        </div>
      )}
    </fieldset>,

    <fieldset key="interests" className="flex flex-col gap-4">
      <legend className="mb-1 font-heading text-xl font-semibold sm:text-2xl">
        {t.interestsTitle}
      </legend>
      <p className="-mt-1 text-sm text-muted-foreground">{t.interestsText}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {(Object.keys(t.interests) as Interest[]).map((interest) => (
          <Choice
            key={interest}
            multiple
            selected={profile.interests.includes(interest)}
            onClick={() =>
              update({
                interests: profile.interests.includes(interest)
                  ? profile.interests.filter((item) => item !== interest)
                  : [...profile.interests, interest],
              })
            }
            icon={INTEREST_ICONS[interest]}
            title={t.interests[interest]}
          />
        ))}
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="wizard-goal" className="text-sm font-medium">
          {t.goalLabel}
        </label>
        <input
          id="wizard-goal"
          value={profile.goal}
          maxLength={300}
          onChange={(event) => update({ goal: event.target.value })}
          placeholder={t.goalPlaceholder}
          className={FIELD}
        />
      </div>
    </fieldset>,

    <fieldset key="school" className="flex flex-col gap-4">
      <legend className="mb-4 font-heading text-xl font-semibold sm:text-2xl">
        {t.schoolTitle}
      </legend>
      <div className="grid gap-3 md:grid-cols-3">
        <Choice
          selected={profile.school === null}
          onClick={() => update({ school: null })}
          icon={Landmark}
          title={t.anySchool}
        />
        {schools.map((school) => (
          <Choice
            key={school.code}
            selected={profile.school === school.code}
            onClick={() => update({ school: school.code })}
            icon={GraduationCap}
            title={school.label}
            text={all.institutions[school.code].name}
          />
        ))}
      </div>
    </fieldset>,

    <div key="results" className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h3 className="font-heading text-xl font-semibold sm:text-2xl">
            {t.resultsTitle}
          </h3>
          <p className="mt-1.5 max-w-2xl text-sm leading-6 text-muted-foreground">
            {t.resultsText}
          </p>
        </div>
        <Button
          variant="outline"
          size="lg"
          className="px-3"
          onClick={() => go(0)}
        >
          <RotateCcw aria-hidden="true" />
          {t.restart}
        </Button>
      </div>
      <div aria-live="polite" aria-busy={loading}>
        {loading ? (
          <ul className="flex flex-col gap-4">
            {[0, 1].map((index) => (
              <li
                key={index}
                className="h-56 animate-pulse rounded-2xl bg-muted"
              />
            ))}
          </ul>
        ) : results.length === 0 ? (
          <p className="rounded-2xl border border-dashed p-8 text-center text-muted-foreground">
            {t.noResults}
          </p>
        ) : (
          <ul className="flex flex-col gap-4">
            {results.map((item) => (
              <ResultCard
                key={item.program.id}
                item={item}
                check={checks[item.program.id] ?? { kind: "error" }}
                profile={profile}
              />
            ))}
          </ul>
        )}
      </div>
      {!loading && gaps.length > 0 && (
        <section
          aria-labelledby="wizard-missing"
          className="rounded-2xl border border-ochre/40 bg-ochre/8 p-5 sm:p-6"
        >
          <h4 id="wizard-missing" className="font-heading font-semibold">
            {t.missingTitle}
          </h4>
          <p className="mt-1 text-sm text-muted-foreground">{t.missingText}</p>
          <ul className="mt-4 flex flex-col gap-3">
            {gaps.map((gap) => (
              <li
                key={gap.key}
                className="flex flex-wrap items-center justify-between gap-3 text-sm"
              >
                <span className="flex min-w-0 flex-1 basis-64 gap-2">
                  <CircleHelp
                    className="mt-0.5 size-4 shrink-0 text-ochre"
                    aria-hidden="true"
                  />
                  {t.missing[gap.key]}
                </span>
                {gap.step !== null && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => go(gap.step ?? 0)}
                  >
                    {t.complete}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {!loading && (
        <div className="flex flex-col gap-3 rounded-2xl bg-deep p-5 text-white sm:flex-row sm:items-center sm:justify-between sm:p-6">
          <div>
            <p className="font-heading font-semibold">{t.nextTitle}</p>
            <p className="mt-1 text-sm text-white/70">{t.chatHint}</p>
          </div>
          <Button
            variant="gold"
            size="xl"
            className="shrink-0"
            onClick={() =>
              openWithDraft(contextMessage(profile, results, checks))
            }
          >
            <MessagesSquare aria-hidden="true" />
            {t.nextChat}
          </Button>
        </div>
      )}
    </div>,
  ]

  return (
    <div className="overflow-hidden rounded-3xl border bg-card shadow-[0_1px_0_rgb(16_36_58/4%),0_30px_60px_-36px_rgb(8_43_76/45%)]">
      <div className="border-b px-5 pt-5 pb-4 sm:px-8 sm:pt-6">
        <div className="flex items-center justify-between gap-4 text-sm">
          <p className="font-medium">{t.progress(step + 1, total)}</p>
          <p className="text-muted-foreground">{t.steps[step]}</p>
        </div>
        <div
          className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted"
          role="progressbar"
          aria-valuemin={1}
          aria-valuemax={total}
          aria-valuenow={step + 1}
          aria-label={t.progress(step + 1, total)}
        >
          <motion.div
            className="h-full rounded-full bg-ochre"
            initial={false}
            animate={{ width: `${((step + 1) / total) * 100}%` }}
            transition={{ type: "spring", stiffness: 200, damping: 30 }}
          />
        </div>
        <ol className="mt-4 hidden gap-2 sm:flex">
          {t.steps.map((label, index) => (
            <li key={label} className="flex-1">
              <button
                type="button"
                disabled={index > step || loading}
                onClick={() => go(index)}
                className={cn(
                  "w-full rounded-md py-1 text-xs font-medium transition-colors enabled:hover:text-foreground disabled:cursor-default",
                  index === step
                    ? "text-foreground"
                    : index < step
                      ? "text-primary"
                      : "text-muted-foreground/60"
                )}
                aria-current={index === step ? "step" : undefined}
              >
                {index < step && (
                  <Check className="me-1 inline size-3.5" aria-hidden="true" />
                )}
                {label}
              </button>
            </li>
          ))}
        </ol>
      </div>

      <div className="relative p-5 sm:p-8">
        <AnimatePresence mode="wait" initial={false} custom={direction}>
          <motion.div
            key={step}
            custom={direction}
            initial={{ opacity: 0, x: slide * direction }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -slide * direction }}
            transition={{ duration: 0.22, ease: "easeOut" }}
          >
            {panels[step]}
          </motion.div>
        </AnimatePresence>

        {step < total - 1 && (
          <div className="mt-8 flex items-center justify-between gap-3 border-t pt-5">
            <Button
              variant="ghost"
              size="lg"
              className="px-3"
              disabled={step === 0}
              onClick={() => go(step - 1)}
            >
              <ArrowLeft className="rtl:rotate-180" aria-hidden="true" />
              {t.back}
            </Button>
            {step === total - 2 ? (
              <Button variant="gold" size="xl" onClick={showResults}>
                {t.showResults}
                <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
              </Button>
            ) : (
              <Button
                size="xl"
                disabled={!canContinue}
                onClick={() => go(step + 1)}
              >
                {t.next}
                <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
