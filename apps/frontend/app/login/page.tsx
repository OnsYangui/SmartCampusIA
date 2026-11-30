import { ClipboardCheck, MessagesSquare } from "lucide-react"
import type { Metadata } from "next"
import Image from "next/image"
import Link from "next/link"
import { Suspense } from "react"

import { LoginForm } from "@/components/login-form"
import {
  LoginBackdrop,
  LoginCard,
  LoginCardPart,
} from "@/components/login-scene"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { getI18n } from "@/lib/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  return {
    title: "Connexion",
    description: "Accédez à votre espace candidat du Groupe NAU.",
  }
}

// Candidates get an account with their pre-registration application (SA-5: POST /applications,
// "crée compte et dossier", consent required); staff accounts are created by an administrator.
// There is therefore no public sign-up form.
export default async function LoginPage() {
  const { t } = await getI18n()
  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="relative isolate flex flex-1 items-center justify-center overflow-hidden bg-deep px-4 pt-10 pb-28 sm:py-16">
        <LoginBackdrop />

        <LoginCard className="w-full max-w-[28rem] overflow-hidden rounded-3xl bg-card text-card-foreground shadow-[0_40px_80px_-30px_rgb(0_0_0/65%)] ring-1 ring-white/10">
          <div className="px-6 pt-8 pb-7 sm:px-10 sm:pt-10">
            <LoginCardPart className="text-center">
              <Image
                src="/brand/nau-blue.png"
                alt="North American Private University"
                width={290}
                height={66}
                priority
                className="mx-auto h-10 w-auto dark:hidden"
              />
              <Image
                src="/brand/nau-white.png"
                alt="North American Private University"
                width={600}
                height={145}
                priority
                className="mx-auto hidden h-10 w-auto dark:block"
              />
              <h1 className="mt-7 font-heading text-3xl font-semibold tracking-tight">
                {t.login.title}
              </h1>
              <span
                aria-hidden="true"
                className="mx-auto mt-3 block h-1 w-10 rounded-full bg-ochre"
              />
              <p className="mx-auto mt-3 max-w-xs text-sm leading-6 text-muted-foreground">
                {t.login.text}
              </p>
            </LoginCardPart>

            <LoginCardPart className="mt-8">
              <Suspense>
                <LoginForm />
              </Suspense>
            </LoginCardPart>
          </div>

          <LoginCardPart className="border-t bg-muted/50 px-6 py-6 sm:px-10">
            <h2 className="font-heading text-base font-semibold">
              {t.login.noAccount}
            </h2>
            <p className="mt-1.5 text-sm leading-6 text-muted-foreground">
              {t.login.noAccountText}
            </p>
            <div className="mt-4 grid gap-2">
              <Button
                variant="default"
                size="lg"
                className="w-full px-4"
                nativeButton={false}
                render={<Link href="/chat" />}
              >
                <MessagesSquare aria-hidden="true" />
                {t.login.startOrientation}
              </Button>
              <Button
                variant="outline"
                size="lg"
                className="w-full px-4"
                nativeButton={false}
                render={<Link href="/#admission" />}
              >
                <ClipboardCheck aria-hidden="true" />
                {t.login.checkEligibility}
              </Button>
            </div>
            <p className="mt-4 text-xs text-muted-foreground">
              {t.login.staffNote}
            </p>
          </LoginCardPart>
        </LoginCard>
      </main>
    </div>
  )
}
