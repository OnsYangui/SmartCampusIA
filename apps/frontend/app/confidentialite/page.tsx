import type { Metadata } from "next"

import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { getI18n } from "@/lib/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t.privacy.title }
}

export default async function PrivacyPage() {
  const { t } = await getI18n()
  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-14 sm:px-6 md:py-20">
        <span
          aria-hidden="true"
          className="mb-5 block h-1 w-12 rounded-full bg-ochre"
        />
        <h1 className="font-heading text-3xl font-semibold tracking-tight sm:text-4xl">
          {t.privacy.title}
        </h1>
        <p className="mt-4 leading-7 text-muted-foreground">
          {t.privacy.intro}
        </p>
        <div className="mt-10 flex flex-col gap-8">
          {t.privacy.sections.map((section) => (
            <section key={section.title}>
              <h2 className="font-heading text-xl font-semibold">
                {section.title}
              </h2>
              <p className="mt-2 leading-7 text-muted-foreground">
                {section.text}
              </p>
            </section>
          ))}
        </div>
      </main>
      <SiteFooter />
    </div>
  )
}
