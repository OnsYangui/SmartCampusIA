"use client"

/** SA-96 — the "Programme" tab of a program: its specialties and its subjects by year. */

import { Plus } from "lucide-react"
import { useEffect, useState } from "react"

import {
  Confirm,
  Dialog,
  ErrorLine,
  Field,
  FormButtons,
  INPUT,
  Publication,
  SECONDARY,
  SMALL,
  Segmented,
  TD,
  TEXTAREA,
  TH,
  ValidityFields,
} from "@/components/catalog/ui"
import {
  MANAGE,
  getJson,
  orNull,
  send,
  type Entry,
  type Program,
  type Specialty,
  type Subject,
} from "@/lib/catalog-admin"
import { cn } from "@/lib/utils"

type Pending = { title: string; text: string; run: () => Promise<void> }

/** Publish / Archive buttons shared by specialties and subjects. */
function EntryActions({
  entry,
  path,
  name,
  onChanged,
  onError,
  onEdit,
  ask,
}: {
  entry: Entry
  path: string
  name: string
  onChanged: () => void
  onError: (message: string) => void
  onEdit: () => void
  ask: (pending: Pending) => void
}) {
  const [busy, setBusy] = useState(false)

  async function act(action: "publish" | "archive") {
    setBusy(true)
    const result = await send(`${path}/${action}`, "POST")
    setBusy(false)
    if (result.ok) onChanged()
    else onError(result.error)
  }

  return (
    <div className="flex items-center justify-end gap-1.5">
      {entry.status === "draft" && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void act("publish")}
          className={cn(
            SMALL,
            "bg-success/10 text-success hover:bg-success/20 disabled:opacity-50"
          )}
        >
          Publier
        </button>
      )}
      <button
        type="button"
        onClick={onEdit}
        className={cn(
          SMALL,
          "bg-secondary text-primary hover:bg-accent dark:text-foreground"
        )}
      >
        Modifier
      </button>
      {entry.status === "published" && (
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            ask({
              title: "Archiver ?",
              text: `« ${name} » ne sera plus proposé aux candidats ni cité par l'assistant. Il reste dans l'historique.`,
              run: () => act("archive"),
            })
          }
          className={cn(
            SMALL,
            "text-muted-foreground hover:bg-muted hover:text-foreground disabled:opacity-50"
          )}
        >
          Archiver
        </button>
      )}
    </div>
  )
}

function SpecialtyForm({
  program,
  specialty,
  onClose,
  onSaved,
}: {
  program: Program
  specialty: Specialty | null
  onClose: () => void
  onSaved: () => void
}) {
  const [code, setCode] = useState(specialty?.code ?? "")
  const [name, setName] = useState(specialty?.name ?? "")
  const [description, setDescription] = useState(specialty?.description ?? "")
  const [from, setFrom] = useState(specialty?.valid_from ?? "")
  const [until, setUntil] = useState(specialty?.valid_until ?? "")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    const body = {
      code: code.trim().toUpperCase(),
      name: name.trim(),
      description: orNull(description),
      is_active: specialty?.is_active ?? true,
      valid_from: orNull(from),
      valid_until: orNull(until),
    }
    const result = specialty
      ? await send(`${MANAGE}/specialties/${specialty.id}`, "PUT", body)
      : await send(`${MANAGE}/programs/${program.id}/specialties`, "POST", body)
    setBusy(false)
    if (result.ok) onSaved()
    else setError(result.error)
  }

  return (
    <Dialog
      title={specialty ? "Modifier la spécialité" : "Nouvelle spécialité"}
      subtitle={
        specialty
          ? undefined
          : "Créée en brouillon : publie-la quand elle est prête."
      }
      onClose={onClose}
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-[9rem_1fr]">
          <Field label="Code">
            <input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              required
              maxLength={20}
              pattern="[A-Z0-9][A-Z0-9\-]*"
              placeholder="FIN"
              className={INPUT}
            />
          </Field>
          <Field label="Nom">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              maxLength={150}
              className={INPUT}
            />
          </Field>
        </div>
        <Field label="Description" optional>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
            className={TEXTAREA}
          />
        </Field>
        <ValidityFields
          from={from}
          until={until}
          onFrom={setFrom}
          onUntil={setUntil}
        />
        <ErrorLine message={error} />
        <FormButtons
          busy={busy}
          label={specialty ? "Enregistrer" : "Ajouter"}
          onClose={onClose}
        />
      </form>
    </Dialog>
  )
}

function SubjectForm({
  program,
  subject,
  year,
  specialties,
  onClose,
  onSaved,
}: {
  program: Program
  subject: Subject | null
  year: number
  specialties: Specialty[]
  onClose: () => void
  onSaved: () => void
}) {
  const [name, setName] = useState(subject?.name ?? "")
  const [studyYear, setStudyYear] = useState(
    String(subject?.study_year ?? year)
  )
  const [semester, setSemester] = useState(String(subject?.semester ?? ""))
  const [credits, setCredits] = useState(subject?.credits ?? "")
  const [specialtyId, setSpecialtyId] = useState(subject?.specialty_id ?? "")
  const [from, setFrom] = useState(subject?.valid_from ?? "")
  const [until, setUntil] = useState(subject?.valid_until ?? "")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    const body = {
      name: name.trim(),
      study_year: Number(studyYear),
      semester: semester ? Number(semester) : null,
      credits: orNull(credits),
      specialty_id: specialtyId || null,
      is_active: subject?.is_active ?? true,
      valid_from: orNull(from),
      valid_until: orNull(until),
    }
    const result = subject
      ? await send(`${MANAGE}/subjects/${subject.id}`, "PUT", body)
      : await send(`${MANAGE}/programs/${program.id}/subjects`, "POST", body)
    setBusy(false)
    if (result.ok) onSaved()
    else setError(result.error)
  }

  return (
    <Dialog
      title={subject ? "Modifier la matière" : "Nouvelle matière"}
      subtitle={
        subject
          ? undefined
          : "Une matière ajoutée reste en brouillon jusqu'à sa publication."
      }
      onClose={onClose}
      wide
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field label="Nom">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            maxLength={200}
            className={INPUT}
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Année">
            <select
              value={studyYear}
              onChange={(e) => setStudyYear(e.target.value)}
              className={INPUT}
            >
              {Array.from({ length: program.duration_years }, (_, i) => (
                <option key={i + 1} value={i + 1}>
                  {i + 1}
                  {i === 0 ? "re" : "e"} année
                </option>
              ))}
            </select>
          </Field>
          <Field label="Semestre" optional>
            <input
              type="number"
              min={1}
              max={12}
              value={semester}
              onChange={(e) => setSemester(e.target.value)}
              className={INPUT}
            />
          </Field>
          <Field label="Crédits" optional>
            <input
              type="number"
              min={0.5}
              step={0.5}
              value={credits}
              onChange={(e) => setCredits(e.target.value)}
              className={INPUT}
            />
          </Field>
        </div>
        <Field label="Spécialité">
          <select
            value={specialtyId}
            onChange={(e) => setSpecialtyId(e.target.value)}
            className={INPUT}
          >
            <option value="">Tronc commun</option>
            {specialties.map((s) => (
              <option key={s.id} value={s.id}>
                {s.code} · {s.name}
              </option>
            ))}
          </select>
        </Field>
        <ValidityFields
          from={from}
          until={until}
          onFrom={setFrom}
          onUntil={setUntil}
        />
        <ErrorLine message={error} />
        <FormButtons
          busy={busy}
          label={subject ? "Enregistrer" : "Ajouter"}
          onClose={onClose}
        />
      </form>
    </Dialog>
  )
}

export function Curriculum({ program }: { program: Program }) {
  const [specialties, setSpecialties] = useState<Specialty[] | null>(null)
  const [subjects, setSubjects] = useState<Subject[] | null>(null)
  const [year, setYear] = useState(1)
  const [refresh, setRefresh] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [editSpecialty, setEditSpecialty] = useState<
    Specialty | null | undefined
  >(undefined)
  const [editSubject, setEditSubject] = useState<Subject | null | undefined>(
    undefined
  )
  const [pending, setPending] = useState<Pending | null>(null)
  const reload = () => setRefresh((n) => n + 1)

  useEffect(() => {
    let cancelled = false
    getJson<Specialty[]>(`${MANAGE}/programs/${program.id}/specialties`).then(
      (items) => !cancelled && setSpecialties(items),
      (e: Error) => !cancelled && setError(e.message)
    )
    return () => {
      cancelled = true
    }
  }, [program.id, refresh])

  useEffect(() => {
    let cancelled = false
    getJson<{ items: Subject[] }>(
      `${MANAGE}/programs/${program.id}/subjects?study_year=${year}&size=100`
    ).then(
      (page) => !cancelled && setSubjects(page.items),
      (e: Error) => !cancelled && setError(e.message)
    )
    return () => {
      cancelled = true
    }
  }, [program.id, year, refresh])

  const specialtyCode = new Map((specialties ?? []).map((s) => [s.id, s.code]))
  const years = Array.from({ length: program.duration_years }, (_, i) => ({
    value: i + 1,
    label: `${i + 1}${i === 0 ? "re" : "e"} année`,
  }))
  const changed = () => {
    setError(null)
    reload()
  }

  return (
    <div className="flex flex-col gap-8">
      <ErrorLine message={error} />

      <section className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold">Spécialités (parcours)</h2>
            <p className="text-sm text-muted-foreground">
              Seules les spécialités publiées et en cours de validité sont
              proposées aux candidats.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setEditSpecialty(null)}
            className={SECONDARY}
          >
            <Plus className="size-4" aria-hidden="true" />
            Ajouter une spécialité
          </button>
        </div>
        {specialties?.length === 0 && (
          <p className="rounded-2xl border border-dashed border-border px-5 py-6 text-center text-sm text-muted-foreground">
            Aucune spécialité : toutes les matières sont en tronc commun.
          </p>
        )}
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {(specialties ?? []).map((specialty, index) => (
            <article
              key={specialty.id}
              style={{ animationDelay: `${index * 50}ms` }}
              className={cn(
                "flex animate-in flex-col gap-3 rounded-2xl border border-border bg-card p-4 transition-all duration-500 fill-mode-both fade-in slide-in-from-bottom-2 hover:-translate-y-0.5 hover:shadow-md",
                specialty.status === "archived" && "opacity-60"
              )}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="rounded-md bg-secondary px-2 py-1 text-[11px] font-bold tracking-wide text-primary dark:text-foreground">
                  {specialty.code}
                </span>
                <Publication entry={specialty} feminine />
              </div>
              <div>
                <h3 className="font-semibold">{specialty.name}</h3>
                {specialty.description && (
                  <p className="mt-0.5 text-sm text-muted-foreground">
                    {specialty.description}
                  </p>
                )}
              </div>
              <EntryActions
                entry={specialty}
                path={`${MANAGE}/specialties/${specialty.id}`}
                name={specialty.name}
                onChanged={changed}
                onError={setError}
                onEdit={() => setEditSpecialty(specialty)}
                ask={setPending}
              />
            </article>
          ))}
        </div>
      </section>

      <section className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold">Matières</h2>
            <p className="text-sm text-muted-foreground">
              Tronc commun ou propres à une spécialité. Une matière ajoutée
              reste en brouillon jusqu&apos;à sa publication.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Segmented
              value={year}
              options={years}
              onChange={setYear}
              label="Année d'études"
            />
            <button
              type="button"
              onClick={() => setEditSubject(null)}
              className={SECONDARY}
            >
              <Plus className="size-4" aria-hidden="true" />
              Ajouter une matière
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-2xl border border-border bg-card">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="bg-muted/50">
              <tr>
                <th className={TH}>Matière</th>
                <th className={TH}>Semestre</th>
                <th className={TH}>Crédits</th>
                <th className={TH}>Spécialité</th>
                <th className={TH}>Publication</th>
                <th className={cn(TH, "text-right")}>Actions</th>
              </tr>
            </thead>
            <tbody key={year}>
              {subjects === null && (
                <tr>
                  <td colSpan={6} className={TD}>
                    <div className="h-10 animate-pulse rounded-lg bg-muted" />
                  </td>
                </tr>
              )}
              {(subjects ?? []).map((subject, index) => (
                <tr
                  key={subject.id}
                  style={{ animationDelay: `${Math.min(index, 10) * 30}ms` }}
                  className={cn(
                    "animate-in transition-colors duration-300 fill-mode-both fade-in slide-in-from-bottom-1 hover:bg-muted/40",
                    subject.status === "archived" && "opacity-60"
                  )}
                >
                  <td className={cn(TD, "font-semibold")}>{subject.name}</td>
                  <td className={cn(TD, "text-muted-foreground")}>
                    {subject.semester ?? "—"}
                  </td>
                  <td className={cn(TD, "text-muted-foreground")}>
                    {subject.credits ? Number(subject.credits) : "—"}
                  </td>
                  <td className={TD}>
                    {subject.specialty_id ? (
                      <span className="rounded-md bg-secondary px-2 py-0.5 text-xs font-semibold text-primary dark:text-foreground">
                        {specialtyCode.get(subject.specialty_id) ?? "—"}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">
                        Tronc commun
                      </span>
                    )}
                  </td>
                  <td className={TD}>
                    <Publication entry={subject} feminine />
                  </td>
                  <td className={TD}>
                    <EntryActions
                      entry={subject}
                      path={`${MANAGE}/subjects/${subject.id}`}
                      name={subject.name}
                      onChanged={changed}
                      onError={setError}
                      onEdit={() => setEditSubject(subject)}
                      ask={setPending}
                    />
                  </td>
                </tr>
              ))}
              {subjects?.length === 0 && (
                <tr>
                  <td
                    colSpan={6}
                    className={cn(
                      TD,
                      "py-10 text-center text-muted-foreground"
                    )}
                  >
                    Aucune matière enregistrée pour cette année.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {editSpecialty !== undefined && (
        <SpecialtyForm
          program={program}
          specialty={editSpecialty}
          onClose={() => setEditSpecialty(undefined)}
          onSaved={() => {
            setEditSpecialty(undefined)
            changed()
          }}
        />
      )}
      {editSubject !== undefined && (
        <SubjectForm
          program={program}
          subject={editSubject}
          year={year}
          specialties={(specialties ?? []).filter(
            (s) => s.status !== "archived"
          )}
          onClose={() => setEditSubject(undefined)}
          onSaved={() => {
            setEditSubject(undefined)
            changed()
          }}
        />
      )}
      {pending && (
        <Confirm
          title={pending.title}
          text={pending.text}
          label="Archiver"
          danger
          onClose={() => setPending(null)}
          onConfirm={() => {
            const run = pending.run
            setPending(null)
            void run()
          }}
        />
      )}
    </div>
  )
}
