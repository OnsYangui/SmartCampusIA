"use client"

import {
  CalendarCheck,
  CircleAlert,
  CircleCheck,
  Clock,
  Loader2,
  MapPin,
} from "lucide-react"
import Link from "next/link"
import { useCallback, useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  AppointmentError,
  bookSlot,
  getOverview,
  type Appointment,
  type Overview,
  type Slot,
} from "@/lib/appointments"
import { formatLongDay, formatRange, groupByDay } from "@/lib/slots"
import { cn } from "@/lib/utils"

const GONE = "Ce créneau n'est plus disponible"

function Details({ slot }: { slot: Slot }) {
  return (
    <dl className="flex flex-col gap-1.5 text-sm">
      <div className="flex items-center gap-2">
        <dt className="sr-only">Date</dt>
        <CalendarCheck
          className="size-4 shrink-0 text-muted-foreground"
          aria-hidden="true"
        />
        <dd className="font-medium">{formatLongDay(slot.starts_at)}</dd>
      </div>
      <div className="flex items-center gap-2">
        <dt className="sr-only">Horaire</dt>
        <Clock
          className="size-4 shrink-0 text-muted-foreground"
          aria-hidden="true"
        />
        <dd>{formatRange(slot)}</dd>
      </div>
      {slot.location && (
        <div className="flex items-center gap-2">
          <dt className="sr-only">Lieu</dt>
          <MapPin
            className="size-4 shrink-0 text-muted-foreground"
            aria-hidden="true"
          />
          <dd>{slot.location}</dd>
        </div>
      )}
    </dl>
  )
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/8 px-4 py-3 text-sm"
    >
      <CircleAlert
        className="mt-0.5 size-4 shrink-0 text-destructive"
        aria-hidden="true"
      />
      {children}
    </p>
  )
}

function Confirmation({ appointment }: { appointment: Appointment }) {
  return (
    <div
      role="status"
      className="flex flex-col gap-4 rounded-2xl border border-primary/25 bg-primary/5 p-6"
    >
      <p className="flex items-center gap-2 font-heading text-xl font-semibold">
        <CircleCheck className="size-5 text-primary" aria-hidden="true" />
        Rendez-vous confirmé
      </p>
      <Details slot={appointment.slot} />
    </div>
  )
}

/**
 * SA-90 — the candidate picks an interview slot. The free slots come from the API; once one is
 * confirmed the page shows it. If someone else took the slot first, the list is refreshed and a
 * message says so.
 */
export function AppointmentBooking() {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [chosen, setChosen] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setOverview(await getOverview())
      setLoadError(null)
    } catch (cause) {
      setLoadError(
        cause instanceof Error ? cause.message : "Une erreur est survenue."
      )
    }
  }, [])

  // First read of the slots; `load` serves the later refreshes (retry, slot taken).
  useEffect(() => {
    let cancelled = false
    getOverview().then(
      (value) => {
        if (!cancelled) setOverview(value)
      },
      (cause) => {
        if (!cancelled) {
          setLoadError(
            cause instanceof Error ? cause.message : "Une erreur est survenue."
          )
        }
      }
    )
    return () => {
      cancelled = true
    }
  }, [])

  async function confirm() {
    if (!chosen || busy) return
    setBusy(true)
    setNotice(null)
    try {
      const appointment = await bookSlot(chosen)
      setOverview({ state: "booked", appointment, slots: [] })
    } catch (cause) {
      if (cause instanceof AppointmentError && cause.status === 409) {
        // Taken meanwhile (or no longer bookable): show the slots that remain.
        setNotice(
          cause.message === GONE
            ? `${GONE} : un autre candidat vient de le réserver. Choisissez-en un autre.`
            : cause.message
        )
        setChosen(null)
        await load()
      } else {
        setNotice(
          cause instanceof Error ? cause.message : "Une erreur est survenue."
        )
      }
    } finally {
      setBusy(false)
    }
  }

  if (loadError) {
    return (
      <div className="flex max-w-xl flex-col items-start gap-3">
        <Notice>{loadError}</Notice>
        <Button variant="outline" onClick={() => void load()}>
          Réessayer
        </Button>
      </div>
    )
  }

  if (!overview) {
    return (
      <p
        role="status"
        className="flex items-center gap-2 text-muted-foreground"
      >
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
        Chargement des créneaux…
      </p>
    )
  }

  if (overview.state === "booked" && overview.appointment) {
    return (
      <div className="flex flex-col gap-5">
        {notice && <Notice>{notice}</Notice>}
        <Confirmation appointment={overview.appointment} />
        <Button
          variant="outline"
          className="w-fit"
          nativeButton={false}
          render={<Link href="/candidat" />}
        >
          Retour à mon espace
        </Button>
      </div>
    )
  }

  if (overview.state === "no_application") {
    return (
      <div className="flex max-w-xl flex-col items-start gap-4">
        <p>
          Envoyez d&apos;abord votre préinscription : le rendez-vous se choisit
          ensuite.
        </p>
        <Button
          nativeButton={false}
          render={<Link href="/candidat/preinscription" />}
        >
          Aller à ma préinscription
        </Button>
      </div>
    )
  }

  if (overview.state === "not_ready") {
    return (
      <div className="flex max-w-xl flex-col items-start gap-4">
        <p>
          Les rendez-vous s&apos;ouvrent une fois votre orientation validée par
          l&apos;établissement. Revenez consulter cette page plus tard.
        </p>
        <Button
          variant="outline"
          nativeButton={false}
          render={<Link href="/candidat" />}
        >
          Retour à mon espace
        </Button>
      </div>
    )
  }

  const groups = groupByDay(overview.slots)
  const picked = overview.slots.find((slot) => slot.id === chosen)

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        void confirm()
      }}
      className="flex flex-col gap-6"
      aria-busy={busy}
    >
      {notice && <Notice>{notice}</Notice>}
      {groups.length === 0 ? (
        <div className="flex max-w-xl flex-col items-start gap-3 rounded-2xl border border-dashed p-6">
          <p>
            Aucun créneau n&apos;est disponible pour le moment. Revenez
            consulter cette page plus tard.
          </p>
          <Button type="button" variant="outline" onClick={() => void load()}>
            Actualiser
          </Button>
        </div>
      ) : (
        <>
          <p className="text-muted-foreground">
            Choisissez le créneau qui vous convient. Les horaires sont ceux de
            Sfax.
          </p>
          {groups.map((group) => (
            <fieldset key={group.day} className="flex flex-col gap-3">
              <legend className="mb-1 font-heading font-semibold">
                {group.label}
              </legend>
              <div className="grid gap-3 sm:grid-cols-2">
                {group.slots.map((slot) => {
                  const selected = chosen === slot.id
                  return (
                    <label
                      key={slot.id}
                      className={cn(
                        "flex cursor-pointer items-start gap-3 rounded-2xl border p-4 transition-colors hover:bg-muted/50",
                        selected && "border-deep bg-deep/5"
                      )}
                    >
                      <input
                        type="radio"
                        name="slot"
                        value={slot.id}
                        checked={selected}
                        disabled={busy}
                        onChange={() => setChosen(slot.id)}
                        className="mt-1 size-4 shrink-0 accent-[var(--primary)]"
                      />
                      <span className="flex flex-col gap-1 text-sm">
                        <span className="font-semibold">
                          {formatRange(slot)}
                        </span>
                        {slot.location && (
                          <span className="text-muted-foreground">
                            {slot.location}
                          </span>
                        )}
                      </span>
                    </label>
                  )
                })}
              </div>
            </fieldset>
          ))}
          <div className="flex flex-col items-start gap-3 border-t pt-6">
            {picked && (
              <p role="status" className="text-sm">
                Vous avez choisi :{" "}
                <strong>{formatLongDay(picked.starts_at)}</strong>, de{" "}
                {formatRange(picked)}.
              </p>
            )}
            <Button type="submit" size="lg" disabled={!chosen || busy}>
              {busy ? (
                <Loader2 className="animate-spin" aria-hidden="true" />
              ) : (
                <CalendarCheck aria-hidden="true" />
              )}
              {busy ? "Réservation en cours…" : "Confirmer ce rendez-vous"}
            </Button>
          </div>
        </>
      )}
    </form>
  )
}
