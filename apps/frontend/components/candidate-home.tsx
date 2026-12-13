"use client"

import { ArrowRight, Loader2 } from "lucide-react"
import Link from "next/link"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { listApplications, type Application } from "@/lib/applications"
import { formatMoment, STEP_FIELDS } from "@/lib/preinscription"

const TOTAL = STEP_FIELDS.flat().length

/** SA-89 — the candidate's space: where the pre-registration stands, and the way to go on. */
export function CandidateHome() {
  const [applications, setApplications] = useState<Application[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    listApplications().then(setApplications, () => {
      setFailed(true)
      setApplications([])
    })
  }, [])

  const draft = applications?.find((item) => item.status === "BROUILLON")
  const sent = applications?.find((item) => item.status !== "BROUILLON")

  let text = "Vous n'avez pas encore commencé votre préinscription."
  let action = "Commencer ma préinscription"
  if (draft) {
    const done = TOTAL - draft.missing_fields.length
    text = `Brouillon enregistré : ${done} information${done > 1 ? "s" : ""} sur ${TOTAL} renseignée${done > 1 ? "s" : ""}.`
    action = "Continuer ma préinscription"
  } else if (sent) {
    text = sent.submitted_at
      ? `Préinscription envoyée le ${formatMoment(sent.submitted_at)}.`
      : "Préinscription envoyée."
    action = "Voir ma préinscription"
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <span
          aria-hidden="true"
          className="mb-5 block h-1 w-12 rounded-full bg-ochre"
        />
        <h1 className="font-heading text-3xl font-semibold tracking-tight sm:text-4xl">
          Espace candidat
        </h1>
        <p className="mt-3 max-w-2xl text-muted-foreground">
          Suivez votre préinscription et choisissez votre rendez-vous. Le QCM
          sera disponible prochainement.
        </p>
      </div>
      <section
        aria-labelledby="home-pre"
        className="flex flex-col gap-4 rounded-2xl border p-6"
      >
        <h2 id="home-pre" className="font-heading text-xl font-semibold">
          Ma préinscription
        </h2>
        {applications === null ? (
          <p
            role="status"
            className="flex items-center gap-2 text-muted-foreground"
          >
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            Chargement…
          </p>
        ) : (
          <>
            {failed ? (
              <p role="alert" className="text-destructive">
                Impossible de charger votre préinscription pour le moment.
              </p>
            ) : (
              <p>{text}</p>
            )}
            <Button
              size="lg"
              className="w-fit"
              nativeButton={false}
              render={<Link href="/candidat/preinscription" />}
            >
              {action}
              <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
            </Button>
          </>
        )}
      </section>
      {sent && (
        <section
          aria-labelledby="home-rdv"
          className="flex flex-col gap-4 rounded-2xl border p-6"
        >
          <h2 id="home-rdv" className="font-heading text-xl font-semibold">
            Mon rendez-vous
          </h2>
          <p>
            Choisissez un créneau d&apos;entretien, ou consultez celui que vous
            avez réservé.
          </p>
          <Button
            size="lg"
            variant="outline"
            className="w-fit"
            nativeButton={false}
            render={<Link href="/candidat/rendez-vous" />}
          >
            Choisir ou voir mon rendez-vous
            <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
          </Button>
        </section>
      )}
            {applications?.some((item) =>
        ["ORIENTATION_VALIDEE", "ENTRETIEN_PLANIFIE"].includes(item.status)
      ) && (
        <section
          aria-labelledby="home-interview"
          className="flex flex-col gap-4 rounded-2xl border p-6"
        >
          <h2
            id="home-interview"
            className="font-heading text-xl font-semibold"
          >
            Mon entretien
          </h2>
          <p>Répondez aux questions de l&apos;entretien, à votre rythme.</p>
          <Button
            size="lg"
            className="w-fit"
            nativeButton={false}
            render={<Link href="/candidat/entretien" />}
          >
            Passer l&apos;entretien
            <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
          </Button>
        </section>
      )}
    </div>
  )
}
