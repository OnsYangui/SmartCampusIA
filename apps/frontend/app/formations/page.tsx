import type { Metadata } from "next"
import { Suspense } from "react"

import { ProgramExplorer } from "@/components/program-explorer"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { getCatalog } from "@/lib/catalog"
import { getI18n } from "@/lib/i18n/server"

export const metadata: Metadata = {
  title: { absolute: "Formations | Groupe NAU" },
  description:
    "Explorez les formations publiées par les établissements du Groupe NAU à Sfax : programme, admission, frais de scolarité.",
}

// SA-86 — the catalogue page: every published programme, each opening its own sheet.
export default async function FormationsPage() {
  const [{ t }, catalog] = await Promise.all([getI18n(), getCatalog()])
  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-14 sm:px-6 md:py-20">
        <span
          aria-hidden="true"
          className="mb-5 block h-1 w-12 rounded-full bg-ochre"
        />
        <h1 className="font-heading text-3xl font-semibold tracking-tight sm:text-4xl">
          {t.programSheet.catalogueTitle}
        </h1>
        <p className="mt-4 max-w-3xl leading-7 text-muted-foreground">
          {t.programSheet.catalogueText}
        </p>
        <div className="mt-10">
          {catalog ? (
            <Suspense>
              <ProgramExplorer catalog={catalog} />
            </Suspense>
          ) : (
            <p className="rounded-2xl border border-dashed p-8 text-center text-muted-foreground">
              {t.programs.unavailable}
            </p>
          )}
        </div>
      </main>
      <SiteFooter />
    </div>
  )
}
