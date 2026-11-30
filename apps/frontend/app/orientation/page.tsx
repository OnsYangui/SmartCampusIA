import {
  ArrowRight,
  BookOpenText,
  CircleCheckBig,
  MessagesSquare,
} from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"

import { OrientationWizard } from "@/components/orientation-wizard"
import { Reveal, RevealItem, RevealList } from "@/components/motion"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { getCatalog } from "@/lib/catalog"
import { getI18n } from "@/lib/i18n/server"

export const metadata: Metadata = {
  title: "Parcours d’orientation",
  description:
    "Construisez votre parcours d’orientation à partir des formations et conditions publiées par le Groupe NAU.",
}

export const dynamic = "force-dynamic"

export default async function OrientationPage() {
  const [{ t }, catalog] = await Promise.all([getI18n(), getCatalog()])
  const steps = [
    {
      icon: BookOpenText,
      title: t.features.items[1].title,
      text: t.features.items[1].text,
    },
    { icon: CircleCheckBig, title: t.wizard.title, text: t.wizard.text },
    {
      icon: MessagesSquare,
      title: t.features.items[0].title,
      text: t.features.items[0].text,
    },
  ]

  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="flex-1">
        <section className="relative isolate overflow-hidden bg-deep py-16 text-white sm:py-24">
          <div
            aria-hidden="true"
            className="absolute end-0 -top-32 -z-10 size-[32rem] rounded-full bg-ochre/10 blur-3xl"
          />
          <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 sm:px-6 lg:grid-cols-[minmax(0,1fr)_24rem] lg:items-end">
            <Reveal>
              <span className="inline-flex rounded-full border border-ochre/50 bg-ochre/10 px-3 py-1 text-sm font-medium text-ochre">
                Parcours guidé
              </span>
              <h1 className="mt-5 max-w-3xl font-heading text-4xl font-bold tracking-tight text-balance sm:text-5xl">
                {t.wizard.title}
              </h1>
              <p className="mt-5 max-w-2xl text-lg leading-8 text-white/75">
                {t.wizard.text}
              </p>
            </Reveal>
            <Reveal
              delay={0.12}
              className="rounded-3xl border border-white/12 bg-white/6 p-6 backdrop-blur-sm"
            >
              <p className="font-heading text-lg font-semibold">
                Une décision appartient à l’établissement
              </p>
              <p className="mt-2 text-sm leading-6 text-white/70">
                Les résultats comparent votre profil aux conditions publiées.
                Ils ne constituent jamais une admission garantie.
              </p>
              <Button
                variant="gold"
                size="lg"
                className="mt-5 w-full"
                nativeButton={false}
                render={<Link href="/chat" />}
              >
                <MessagesSquare aria-hidden="true" />
                {t.hero.ctaChat}
              </Button>
            </Reveal>
          </div>
        </section>

        <section className="py-14 sm:py-20">
          <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
            <RevealList className="grid gap-4 md:grid-cols-3">
              {steps.map((step, index) => {
                const Icon = step.icon
                return (
                  <RevealItem
                    key={step.title}
                    className="rounded-2xl border bg-card p-6 shadow-[0_18px_42px_-34px_rgb(10_35_66/45%)]"
                  >
                    <span className="grid size-11 place-items-center rounded-xl bg-ochre/15 text-ochre">
                      <Icon className="size-5" aria-hidden="true" />
                    </span>
                    <p className="mt-5 text-sm font-medium text-ochre-strong">
                      0{index + 1}
                    </p>
                    <h2 className="mt-1 font-heading text-xl font-semibold">
                      {step.title}
                    </h2>
                    <p className="mt-2 text-sm leading-6 text-muted-foreground">
                      {step.text}
                    </p>
                  </RevealItem>
                )
              })}
            </RevealList>
            <Reveal className="mt-14" id="parcours">
              {catalog?.length ? (
                <OrientationWizard catalog={catalog} />
              ) : (
                <div className="rounded-3xl border border-dashed p-8 text-center text-muted-foreground">
                  {t.eligibility.unavailable}
                </div>
              )}
            </Reveal>
            <Reveal className="mt-10 flex justify-center">
              <Button
                variant="outline"
                size="lg"
                nativeButton={false}
                render={<Link href="/#formations" />}
              >
                {t.hero.ctaPrograms}
                <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
              </Button>
            </Reveal>
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  )
}
