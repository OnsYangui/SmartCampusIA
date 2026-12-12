import type { Metadata } from "next"
import { Suspense } from "react"

import { PreinscriptionForm } from "@/components/preinscription-form"
import { RequireRole } from "@/components/require-role"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

export const metadata: Metadata = { title: "Préinscription" }

// SA-89 — the pre-registration form of the candidate.
export default function PreinscriptionPage() {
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
            Ma préinscription
          </h1>
          <Suspense>
            <PreinscriptionForm />
          </Suspense>
        </main>
        <SiteFooter />
      </div>
    </RequireRole>
  )
}
