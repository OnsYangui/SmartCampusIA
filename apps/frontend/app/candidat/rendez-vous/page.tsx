import type { Metadata } from "next"

import { AppointmentBooking } from "@/components/appointment-booking"
import { RequireRole } from "@/components/require-role"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

export const metadata: Metadata = { title: "Rendez-vous" }

// SA-90 — the candidate chooses an interview slot.
export default function AppointmentPage() {
  return (
    <RequireRole roles={["candidate"]}>
      <div className="flex min-h-svh flex-col">
        <SiteHeader />
        <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 sm:px-6 md:py-14">
          <span
            aria-hidden="true"
            className="mb-5 block h-1 w-12 rounded-full bg-ochre"
          />
          <h1 className="mb-8 font-heading text-3xl font-semibold tracking-tight sm:text-4xl">
            Mon rendez-vous
          </h1>
          <AppointmentBooking />
        </main>
        <SiteFooter />
      </div>
    </RequireRole>
  )
}
