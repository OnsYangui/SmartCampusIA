import type { Slot } from "@/lib/appointments"

// SA-90 — how the slots are written and grouped. No React here.

// Every visitor reads the same local time: the interviews take place in Sfax.
const ZONE = "Africa/Tunis"

const DAY_KEY = new Intl.DateTimeFormat("en-CA", { timeZone: ZONE })
const LONG_DAY = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "full",
  timeZone: ZONE,
})
const TIME = new Intl.DateTimeFormat("fr-FR", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: ZONE,
})

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** "Jeudi 17 décembre 2026" */
export function formatLongDay(value: string): string {
  return capitalize(LONG_DAY.format(new Date(value)))
}

/** "10:00 – 10:30" */
export function formatRange(slot: Slot): string {
  return `${TIME.format(new Date(slot.starts_at))} – ${TIME.format(new Date(slot.ends_at))}`
}

export type DayGroup = { day: string; label: string; slots: Slot[] }

/** The slots by day (in Tunis time), the earliest first. */
export function groupByDay(slots: Slot[]): DayGroup[] {
  const days = new Map<string, DayGroup>()
  for (const slot of [...slots].sort((a, b) =>
    a.starts_at.localeCompare(b.starts_at)
  )) {
    const day = DAY_KEY.format(new Date(slot.starts_at))
    const group = days.get(day) ?? {
      day,
      label: formatLongDay(slot.starts_at),
      slots: [],
    }
    group.slots.push(slot)
    days.set(day, group)
  }
  return [...days.values()]
}
