"use client"

import { Compass } from "lucide-react"
import Link from "next/link"

import { useChat } from "@/components/chat/chat-provider"
import { useI18n } from "@/components/i18n-provider"
import { BAC_SECTIONS } from "@/lib/catalog"

const CHIP =
  "inline-flex min-h-9 items-center rounded-full border border-border bg-background px-3.5 py-1.5 text-sm font-medium transition-colors hover:border-primary/40 hover:bg-primary/5 focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none disabled:opacity-55"

// SA-87 — the agent asks for the diploma and the interests. The API does not say which question
// it asked, so it is recognised by the word "baccalauréat" in each language of the question.
const PROFILE_QUESTION = /baccalaur|\bbac\b|الباك/i

// SA-76 — the questions of a démarche (pre-registration, interview booking) also name the
// baccalauréat (average, year): they are answered by typing, so these chips stay hidden.
const DEMARCHES = ["preinscrire", "reserver_entretien"]

/** Quick answers under the agent's request for the visitor's profile (diploma, interests). */
export function ProfileReply() {
  const { messages, pending, send } = useChat()
  const { t: all } = useI18n()
  const t = all.chat.profileReply
  const last = messages[messages.length - 1]
  if (
    pending ||
    last?.role !== "assistant" ||
    last.status !== "clarification" ||
    !PROFILE_QUESTION.test(last.content) ||
    last.tools?.some((tool) => DEMARCHES.includes(tool))
  ) {
    return null
  }

  return (
    <section
      aria-label={t.title}
      className="flex max-w-xl flex-col gap-3 rounded-2xl border border-primary/20 bg-card px-5 py-4 shadow-sm"
    >
      <p className="text-sm font-medium">{t.title}</p>
      <ul className="flex flex-wrap gap-2">
        {BAC_SECTIONS.map((section) => (
          <li key={section}>
            <button
              type="button"
              className={CHIP}
              onClick={() =>
                void send(
                  t.bac(all.eligibility.bacSections[section] ?? section)
                )
              }
            >
              {all.eligibility.bacSections[section] ?? section}
            </button>
          </li>
        ))}
      </ul>
      <ul className="flex flex-wrap gap-2">
        {Object.values(all.wizard.interests).map((label) => (
          <li key={label}>
            <button
              type="button"
              className={CHIP}
              onClick={() => void send(t.interest(label))}
            >
              {label}
            </button>
          </li>
        ))}
      </ul>
      <Link
        href="/orientation#parcours"
        className="inline-flex w-fit items-center gap-2 text-sm font-semibold text-primary underline underline-offset-2"
      >
        <Compass className="size-4" aria-hidden="true" />
        {t.guided}
      </Link>
    </section>
  )
}
