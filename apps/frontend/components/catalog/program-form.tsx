"use client"

/** SA-96 — create or edit a program, in the side panel of the mock-up. */

import { useState } from "react"

import {
  Drawer,
  ErrorLine,
  Field,
  INPUT,
  OUTLINE,
  PRIMARY,
  StatusBadge,
  TEXTAREA,
  ValidityFields,
} from "@/components/catalog/ui"
import type { User } from "@/lib/auth"
import {
  MANAGE,
  PROGRAM_TYPES,
  orNull,
  send,
  type Institution,
  type Program,
} from "@/lib/catalog-admin"

export function ProgramForm({
  user,
  program,
  institutions,
  onClose,
  onSaved,
}: {
  user: User
  /** null: a new program. */
  program: Program | null
  institutions: Institution[]
  onClose: () => void
  onSaved: (program: Program) => void
}) {
  const isAdmin = user.role === "admin"
  const [institutionId, setInstitutionId] = useState(
    program?.institution_id ?? (isAdmin ? "" : (user.institution_id ?? ""))
  )
  const [code, setCode] = useState(program?.code ?? "")
  const [type, setType] = useState(program?.type ?? "licence")
  const [name, setName] = useState(program?.name ?? "")
  const [field, setField] = useState(program?.field ?? "")
  const [years, setYears] = useState(String(program?.duration_years ?? 3))
  const [description, setDescription] = useState(program?.description ?? "")
  const [outcomes, setOutcomes] = useState(program?.career_outcomes ?? "")
  const [from, setFrom] = useState(program?.valid_from ?? "")
  const [until, setUntil] = useState(program?.valid_until ?? "")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!institutionId) {
      setError("Choisis l'établissement.")
      return
    }
    setBusy(true)
    setError(null)
    const body = {
      institution_id: institutionId,
      code: code.trim().toUpperCase(),
      name: name.trim(),
      type,
      field: orNull(field),
      duration_years: Number(years),
      description: orNull(description),
      career_outcomes: orNull(outcomes),
      is_active: program?.is_active ?? true,
      valid_from: orNull(from),
      valid_until: orNull(until),
    }
    const result = program
      ? await send<Program>(`${MANAGE}/programs/${program.id}`, "PUT", body)
      : await send<Program>(`${MANAGE}/programs`, "POST", body)
    setBusy(false)
    if (!result.ok) {
      setError(result.error)
      return
    }
    onSaved(result.data)
  }

  return (
    <Drawer
      title={program ? "Modifier la formation" : "Nouvelle formation"}
      subtitle="Programme, admission et tarifs se complètent ensuite dans la fiche."
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} className={OUTLINE}>
            Annuler
          </button>
          <button
            type="submit"
            form="program-form"
            disabled={busy}
            className={PRIMARY}
          >
            {busy
              ? "Enregistrement…"
              : program
                ? "Enregistrer"
                : "Créer la formation"}
          </button>
        </>
      }
    >
      <form id="program-form" onSubmit={submit} className="flex flex-col gap-5">
        {isAdmin ? (
          <Field label="Établissement">
            <select
              value={institutionId}
              onChange={(e) => setInstitutionId(e.target.value)}
              disabled={!!program}
              className={INPUT}
            >
              <option value="">Choisir…</option>
              {institutions.map((institution) => (
                <option key={institution.id} value={institution.id}>
                  {institution.code} · {institution.name}
                </option>
              ))}
            </select>
          </Field>
        ) : (
          <p className="rounded-xl bg-muted px-3.5 py-2.5 text-sm text-muted-foreground">
            La formation est créée dans ton établissement.
          </p>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Code" hint="Majuscules, chiffres et tirets.">
            <input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              required
              maxLength={30}
              pattern="[A-Z0-9][A-Z0-9\-]*"
              placeholder="IIT-MS-IA"
              className={INPUT}
            />
          </Field>
          <Field label="Type">
            <select
              value={type}
              onChange={(e) => setType(e.target.value)}
              className={INPUT}
            >
              {PROGRAM_TYPES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <Field label="Nom de la formation">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            maxLength={200}
            className={INPUT}
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-[1fr_9rem]">
          <Field label="Domaine" optional>
            <input
              value={field}
              onChange={(e) => setField(e.target.value)}
              maxLength={100}
              className={INPUT}
            />
          </Field>
          <Field label="Durée (années)">
            <input
              type="number"
              min={1}
              max={5}
              value={years}
              onChange={(e) => setYears(e.target.value)}
              required
              className={INPUT}
            />
          </Field>
        </div>

        <Field label="Description" optional>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={3}
            className={TEXTAREA}
          />
        </Field>
        <Field label="Débouchés" optional>
          <textarea
            value={outcomes}
            onChange={(e) => setOutcomes(e.target.value)}
            rows={3}
            className={TEXTAREA}
          />
        </Field>

        <div className="flex flex-col gap-3 rounded-2xl border border-border bg-muted/40 p-4">
          <span className="text-sm font-bold">Validité et publication</span>
          <ValidityFields
            from={from}
            until={until}
            onFrom={setFrom}
            onUntil={setUntil}
          />
          <p className="flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground">
            <StatusBadge status={program?.status ?? "draft"} feminine />
            {program
              ? program.status === "archived"
                ? "Enregistrer la remet en brouillon."
                : "La publication se fait depuis la liste ou la fiche."
              : "Créée en brouillon : publie-la depuis sa fiche quand elle est prête."}
          </p>
        </div>

        <ErrorLine message={error} />
      </form>
    </Drawer>
  )
}
