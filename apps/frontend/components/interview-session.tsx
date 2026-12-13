"use client"

import { CircleAlert, CircleCheck, Loader2 } from "lucide-react"
import Link from "next/link"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { listApplications, type Application } from "@/lib/applications"
import {
  INTERVIEW_READY_STATES,
  InterviewError,
  MAX_ANSWER_LENGTH,
  abandonInterview,
  getCurrentInterview,
  getInterview,
  sendAnswer,
  startInterview,
  type Interview,
} from "@/lib/interview"
import { cn } from "@/lib/utils"

// SA-79 — the candidate answers the interview questions one after the other.

const DIFFICULTY: Record<string, string> = {
  easy: "Facile",
  medium: "Moyenne",
  hard: "Difficile",
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/8 px-4 py-3 text-sm"
    >
      <CircleAlert
        className="mt-0.5 size-4 shrink-0 text-destructive"
        aria-hidden="true"
      />
      {children}
    </p>
  )
}

function Progress({ answered, total }: { answered: number; total: number }) {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground">
        {answered} réponse{answered > 1 ? "s" : ""} sur {total}
      </p>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={answered}
        className="h-2 overflow-hidden rounded-full bg-muted"
      >
        <div
          className="h-full rounded-full bg-primary transition-all"
          style={{ width: `${total ? (answered / total) * 100 : 0}%` }}
        />
      </div>
    </div>
  )
}

/** The application that can take the interview, and its open interview if any. */
async function loadState(): Promise<{
  application: Application | null
  interview: Interview | null
}> {
  const applications = await listApplications()
  const application =
    applications.find((item) => INTERVIEW_READY_STATES.includes(item.status)) ??
    null
  if (!application) return { application: null, interview: null }
  try {
    // Resume where the candidate stopped (page reloaded, other device...).
    return { application, interview: await getCurrentInterview(application.id) }
  } catch (caught) {
    if (caught instanceof InterviewError && caught.status === 404) {
      return { application, interview: null }
    }
    throw caught
  }
}

export function InterviewSession() {
  const [application, setApplication] = useState<Application | null>(null)
  const [interview, setInterview] = useState<Interview | null>(null)
  const [ready, setReady] = useState<boolean | null>(null) // null: loading
  const [answer, setAnswer] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    loadState().then(
      (state) => {
        if (cancelled) return
        setApplication(state.application)
        setInterview(state.interview)
        setReady(Boolean(state.application))
      },
      (caught) => {
        if (cancelled) return
        setReady(false)
        setError(
          caught instanceof Error ? caught.message : "Une erreur est survenue."
        )
      }
    )
    return () => {
      cancelled = true
    }
  }, [])

  async function run(action: () => Promise<Interview>) {
    setBusy(true)
    setError(null)
    try {
      setInterview(await action())
      setAnswer("")
    } catch (caught) {
      const message =
        caught instanceof Error ? caught.message : "Une erreur est survenue."
      setError(message)
      // The question moved on (answer sent twice, other tab): show the current state again.
      if (
        caught instanceof InterviewError &&
        caught.status === 409 &&
        interview
      ) {
        try {
          setInterview(await getInterview(interview.id))
        } catch {
          // keep the message above
        }
      }
    } finally {
      setBusy(false)
    }
  }

  if (ready === null) {
    return (
      <p
        role="status"
        className="flex items-center gap-2 text-muted-foreground"
      >
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
        Chargement…
      </p>
    )
  }

  if (!application) {
    return (
      <div className="flex flex-col gap-4">
        {error && <Notice>{error}</Notice>}
        <p className="rounded-2xl border p-6">
          L&apos;entretien sera accessible une fois votre orientation validée.
        </p>
        <Button
          variant="outline"
          className="w-fit"
          nativeButton={false}
          render={<Link href="/candidat" />}
        >
          Retour à mon espace
        </Button>
      </div>
    )
  }

  if (interview?.status === "completed") {
    return (
      <div
        role="status"
        className="flex flex-col gap-4 rounded-2xl border border-primary/25 bg-primary/5 p-6"
      >
        <CircleCheck className="size-6 text-primary" aria-hidden="true" />
        <h2 className="font-heading text-xl font-semibold">
          Entretien terminé
        </h2>
        <p>
          Merci : vos {interview.progress.total} réponses ont été enregistrées.
        </p>
        <Button
          variant="outline"
          className="w-fit"
          nativeButton={false}
          render={<Link href="/candidat" />}
        >
          Retour à mon espace
        </Button>
      </div>
    )
  }

  if (interview?.status !== "in_progress" || !interview.question) {
    return (
      <div className="flex flex-col gap-4 rounded-2xl border p-6">
        {error && <Notice>{error}</Notice>}
        {interview?.status === "abandoned" && (
          <p>Votre entretien précédent a été arrêté.</p>
        )}
        <p>
          Vous allez répondre à quelques questions sur votre domaine. Vous
          pouvez quitter la page et reprendre plus tard.
        </p>
        <Button
          size="lg"
          className="w-fit"
          disabled={busy}
          onClick={() => void run(() => startInterview(application.id))}
        >
          {busy && <Loader2 className="animate-spin" aria-hidden="true" />}
          Commencer l&apos;entretien
        </Button>
      </div>
    )
  }

  const { question, progress } = interview
  const tooLong = answer.length > MAX_ANSWER_LENGTH
  const empty = answer.trim().length === 0

  return (
    <div className="flex flex-col gap-6">
      <Progress answered={progress.answered} total={progress.total} />
      <section
        aria-labelledby="question-title"
        className="flex flex-col gap-4 rounded-2xl border p-6"
      >
        <p className="text-sm text-muted-foreground">
          Question {question.position} sur {progress.total}
          {question.topic ? ` · ${question.topic}` : ""} ·{" "}
          {DIFFICULTY[question.difficulty]}
        </p>
        <h2 id="question-title" className="font-heading text-xl font-semibold">
          {question.text}
        </h2>
        <label className="flex flex-col gap-2 text-sm font-medium">
          Votre réponse
          <textarea
            value={answer}
            onChange={(event) => setAnswer(event.target.value)}
            rows={8}
            disabled={busy}
            aria-invalid={tooLong}
            className={cn(
              "w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-base font-normal transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 aria-invalid:border-destructive md:text-sm dark:bg-input/30"
            )}
          />
          <span
            className={cn(
              "text-xs font-normal",
              tooLong ? "text-destructive" : "text-muted-foreground"
            )}
          >
            {answer.length} / {MAX_ANSWER_LENGTH}
          </span>
        </label>
        {error && <Notice>{error}</Notice>}
        <div className="flex flex-wrap gap-3">
          <Button
            size="lg"
            disabled={busy || empty || tooLong}
            onClick={() =>
              void run(() => sendAnswer(interview.id, question.id, answer))
            }
          >
            {busy && <Loader2 className="animate-spin" aria-hidden="true" />}
            {progress.answered + 1 === progress.total
              ? "Terminer l'entretien"
              : "Question suivante"}
          </Button>
          <Button
            size="lg"
            variant="outline"
            disabled={busy}
            onClick={() => {
              if (
                window.confirm(
                  "Arrêter l'entretien ? Il ne pourra pas être repris : vous devrez en commencer un nouveau."
                )
              )
                void run(() => abandonInterview(interview.id))
            }}
          >
            Arrêter
          </Button>
        </div>
      </section>
    </div>
  )
}
