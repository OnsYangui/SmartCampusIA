import type { Metadata } from "next"

import { CandidateHome } from "@/components/candidate-home"
import { RequireRole } from "@/components/require-role"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

export const metadata: Metadata = { title: "Espace candidat" }

export default function CandidatPage() {
  return (
    <RequireRole roles={["candidate"]}>
      <div className="flex min-h-svh flex-col">
        <SiteHeader />
        <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10 sm:px-6 md:py-14">
          <CandidateHome />
        </main>
        <SiteFooter />
      </div>
    </RequireRole>
  )
}
