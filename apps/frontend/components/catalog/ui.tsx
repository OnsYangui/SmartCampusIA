"use client"

/** SA-96 — building blocks shared by the catalogue screens, in the style of /documents. */

import { X } from "lucide-react"

import { STATUS, validityText, type Status } from "@/lib/catalog-admin"
import { cn } from "@/lib/utils"

export const INPUT =
  "h-11 w-full rounded-xl border border-input bg-card px-3.5 text-[15px] font-normal text-foreground outline-none transition-shadow focus:border-ring focus:ring-4 focus:ring-ring/15"
export const TEXTAREA =
  "w-full rounded-xl border border-input bg-card px-3.5 py-2.5 text-[15px] leading-relaxed font-normal text-foreground outline-none transition-shadow focus:border-ring focus:ring-4 focus:ring-ring/15"
export const PRIMARY =
  "inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-primary px-5 text-sm font-semibold text-primary-foreground transition-all hover:-translate-y-px hover:bg-primary/85 hover:shadow-lg hover:shadow-primary/20 disabled:pointer-events-none disabled:opacity-50"
export const SECONDARY =
  "inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-secondary px-4 text-sm font-semibold text-secondary-foreground transition-colors hover:bg-accent disabled:opacity-50"
export const OUTLINE =
  "inline-flex h-10 items-center justify-center gap-2 rounded-xl border border-input px-4 text-sm font-semibold text-foreground transition-colors hover:bg-muted disabled:opacity-50"
export const SMALL =
  "h-8 rounded-lg px-3 text-[13px] font-semibold transition-colors"

export function StatusBadge({
  status,
  feminine,
}: {
  status: Status
  feminine?: boolean
}) {
  const { label, tone } = STATUS[status]
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold transition-colors",
        tone
      )}
    >
      <span
        className={cn(
          "size-1.5 rounded-full bg-current",
          status === "draft" && "animate-pulse"
        )}
      />
      {feminine && status !== "draft" ? `${label}e` : label}
    </span>
  )
}

/** Status and validity, one under the other, as in the tables of the mock-ups. */
export function Publication({
  entry,
  feminine,
}: {
  entry: {
    status: Status
    valid_from: string | null
    valid_until: string | null
  }
  feminine?: boolean
}) {
  return (
    <span className="flex flex-col items-start gap-1">
      <StatusBadge status={entry.status} feminine={feminine} />
      <span className="text-xs whitespace-nowrap text-muted-foreground">
        {validityText(entry.valid_from, entry.valid_until)}
      </span>
    </span>
  )
}

export function ErrorLine({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p
      role="alert"
      className="animate-in rounded-xl bg-destructive/5 px-3.5 py-2.5 text-sm text-destructive fade-in"
    >
      {message}
    </p>
  )
}

export function Field({
  label,
  hint,
  optional,
  children,
  className,
}: {
  label: string
  hint?: string
  optional?: boolean
  children: React.ReactNode
  className?: string
}) {
  return (
    <label
      className={cn("flex flex-col gap-1.5 text-sm font-semibold", className)}
    >
      <span>
        {label}
        {optional && (
          <span className="font-normal text-muted-foreground">
            {" "}
            (facultatif)
          </span>
        )}
      </span>
      {children}
      {hint && (
        <span className="text-[13px] font-normal text-muted-foreground">
          {hint}
        </span>
      )}
    </label>
  )
}

/** "Valable à partir du" and "Jusqu'au": the validity of every catalogue entry. */
export function ValidityFields({
  from,
  until,
  onFrom,
  onUntil,
}: {
  from: string
  until: string
  onFrom: (value: string) => void
  onUntil: (value: string) => void
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Field label="Valable à partir du" hint="Obligatoire pour publier.">
        <input
          type="date"
          value={from}
          onChange={(e) => onFrom(e.target.value)}
          className={INPUT}
        />
      </Field>
      <Field label="Jusqu'au" optional>
        <input
          type="date"
          value={until}
          min={from || undefined}
          onChange={(e) => onUntil(e.target.value)}
          className={INPUT}
        />
      </Field>
    </div>
  )
}

function CloseButton({ onClose }: { onClose: () => void }) {
  return (
    <button
      type="button"
      aria-label="Fermer"
      onClick={onClose}
      className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground transition-colors hover:bg-accent"
    >
      <X className="size-4" aria-hidden="true" />
    </button>
  )
}

/** Side panel that slides in from the right (program form). */
export function Drawer({
  title,
  subtitle,
  onClose,
  footer,
  children,
}: {
  title: string
  subtitle: string
  onClose: () => void
  footer: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div className="fixed inset-0 z-60 flex justify-end">
      <div
        className="absolute inset-0 animate-in bg-deep/45 fade-in"
        onClick={onClose}
      />
      <aside
        role="dialog"
        aria-label={title}
        className="relative flex h-full w-full max-w-xl animate-in flex-col bg-card shadow-2xl duration-300 fade-in slide-in-from-right-12"
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-7 pt-7 pb-5">
          <div className="flex flex-col gap-1">
            <span className="text-xs font-semibold tracking-[0.08em] text-ochre-strong uppercase dark:text-ochre">
              Catalogue
            </span>
            <h2 className="font-heading text-2xl font-semibold text-primary dark:text-foreground">
              {title}
            </h2>
            <p className="text-sm text-muted-foreground">{subtitle}</p>
          </div>
          <CloseButton onClose={onClose} />
        </div>
        <div className="flex-1 overflow-y-auto px-7 py-6">{children}</div>
        <div className="flex justify-end gap-3 border-t border-border px-7 py-4">
          {footer}
        </div>
      </aside>
    </div>
  )
}

/** Centred window (specialty, subject, fee forms and confirmations). */
export function Dialog({
  title,
  subtitle,
  onClose,
  children,
  wide,
}: {
  title: string
  subtitle?: string
  onClose: () => void
  children: React.ReactNode
  wide?: boolean
}) {
  return (
    <div className="fixed inset-0 z-60 flex items-center justify-center p-4">
      <div
        className="absolute inset-0 animate-in bg-deep/55 fade-in"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-label={title}
        className={cn(
          "relative flex max-h-[90svh] w-full animate-in flex-col gap-5 overflow-y-auto rounded-3xl bg-card p-7 shadow-2xl duration-300 zoom-in-95 fade-in slide-in-from-bottom-2",
          wide ? "max-w-2xl" : "max-w-lg"
        )}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-foreground">{title}</h2>
            {subtitle && (
              <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
            )}
          </div>
          <CloseButton onClose={onClose} />
        </div>
        {children}
      </div>
    </div>
  )
}

export function FormButtons({
  busy,
  label,
  onClose,
}: {
  busy: boolean
  label: string
  onClose: () => void
}) {
  return (
    <div className="flex justify-end gap-3">
      <button type="button" onClick={onClose} className={OUTLINE}>
        Annuler
      </button>
      <button type="submit" disabled={busy} className={PRIMARY}>
        {busy ? "Enregistrement…" : label}
      </button>
    </div>
  )
}

/** Asks before an action that changes what candidates see. */
export function Confirm({
  title,
  text,
  label,
  danger,
  onConfirm,
  onClose,
}: {
  title: string
  text: string
  label: string
  danger?: boolean
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      <p className="text-[15px] leading-relaxed text-muted-foreground">
        {text}
      </p>
      <div className="flex justify-end gap-3">
        <button type="button" onClick={onClose} className={OUTLINE}>
          Annuler
        </button>
        <button
          type="button"
          onClick={onConfirm}
          className={cn(
            PRIMARY,
            danger &&
              "bg-destructive hover:bg-destructive/85 hover:shadow-destructive/20"
          )}
        >
          {label}
        </button>
      </div>
    </Dialog>
  )
}

export function Kpi({
  value,
  label,
  tone,
  delay = 0,
}: {
  value: number
  label: string
  tone: string
  delay?: number
}) {
  return (
    <div
      style={{ animationDelay: `${delay}ms` }}
      className="flex animate-in items-center gap-4 rounded-2xl border border-border bg-card px-5 py-4 transition-all duration-500 fill-mode-both fade-in slide-in-from-bottom-3 hover:-translate-y-0.5 hover:shadow-md"
    >
      <span
        className={cn(
          "flex size-11 shrink-0 items-center justify-center rounded-xl text-xl font-bold",
          tone
        )}
      >
        {value}
      </span>
      <span className="text-sm text-muted-foreground">{label}</span>
    </div>
  )
}

/** Pills such as "Toutes · 4 / Publiées · 3". */
export function Segmented<T extends string | number>({
  value,
  options,
  onChange,
  label,
}: {
  value: T
  options: { value: T; label: string }[]
  onChange: (value: T) => void
  label: string
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="flex gap-1.5 rounded-xl bg-muted p-1"
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={value === option.value}
          onClick={() => onChange(option.value)}
          className={cn(
            "h-8 rounded-lg px-3.5 text-sm whitespace-nowrap transition-all",
            value === option.value
              ? "bg-card font-semibold text-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  )
}

export const TH =
  "px-4 py-3 text-left text-xs font-semibold tracking-wide text-muted-foreground uppercase"
export const TD = "border-t border-border px-4 py-3.5 align-middle"
