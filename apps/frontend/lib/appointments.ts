import { apiFetch } from "@/lib/auth"

// SA-90 — client of the appointment API (/appointments).

export type Slot = {
  id: string
  starts_at: string
  ends_at: string
  location: string | null
}

export type Appointment = {
  id: string
  status: string
  slot: Slot
  created_at: string
}

/** nothing to book yet, free slots to choose from, or already booked */
export type Overview = {
  state: "no_application" | "not_ready" | "open" | "booked"
  appointment: Appointment | null
  slots: Slot[]
}

export class AppointmentError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await apiFetch(path, init)
  } catch {
    throw new AppointmentError(0, "Impossible de joindre le serveur.")
  }
  if (!response.ok) {
    let message = "Une erreur est survenue."
    try {
      const body = await response.json()
      if (typeof body?.message === "string") message = body.message
    } catch {
      // keep the generic message
    }
    throw new AppointmentError(response.status, message)
  }
  return response.json() as Promise<T>
}

export function getOverview(): Promise<Overview> {
  return request<Overview>("/appointments/overview")
}

/** Books a slot: confirmed at once, or 409 when it is no longer free. */
export function bookSlot(slotId: string): Promise<Appointment> {
  return request<Appointment>("/appointments", {
    method: "POST",
    body: JSON.stringify({ slot_id: slotId }),
  })
}
