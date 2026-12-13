"use client"

import {
  BookOpenText,
  ChevronRight,
  CircleHelp,
  FileText,
  MessageCircleMore,
  PanelLeftClose,
  Plus,
  Sparkles,
} from "lucide-react"
import { motion, useReducedMotion } from "motion/react"
import type { ComponentType } from "react"

import { useChat } from "@/components/chat/chat-provider"
import { visibleText } from "@/components/chat/procedure-view"
import { useI18n } from "@/components/i18n-provider"
import { cn } from "@/lib/utils"

// Same order as the suggestions of every translation.
const QUICK_ICONS: ComponentType<{ className?: string }>[] = [
  CircleHelp,
  BookOpenText,
  FileText,
  FileText,
]

export function OrientationSidebar({
  collapsed,
  onToggle,
  className,
}: {
  collapsed: boolean
  onToggle: () => void
  className?: string
}) {
  const { t } = useI18n()
  const { messages, newConversation, send, pending } = useChat()
  const reduceMotion = useReducedMotion()
  const hasConversation = messages.length > 0
  const last = messages.at(-1)

  return (
    <aside
      aria-label={t.chat.navLabel}
      className={cn(
        "relative flex h-full w-[21rem] shrink-0 flex-col overflow-x-hidden overflow-y-auto border-e border-border/80 bg-card/90 shadow-[12px_0_36px_-30px_rgb(10_35_66/35%)] backdrop-blur-sm transition-[width] duration-300 motion-reduce:transition-none",
        collapsed && "w-0 border-e-0",
        className
      )}
    >
      <div className={cn("min-w-[21rem] p-5", collapsed && "invisible")}>
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => void newConversation()}
            disabled={pending}
            className="flex min-h-12 flex-1 items-center gap-3 rounded-2xl bg-primary/10 px-4 text-sm font-semibold text-primary transition-colors hover:bg-primary/15 focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-55"
          >
            <Plus className="size-5" aria-hidden="true" />
            {t.chat.newConversation}
          </button>
          <button
            type="button"
            onClick={onToggle}
            className="grid size-11 shrink-0 place-items-center rounded-xl text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none"
            aria-label={t.chat.collapse}
          >
            <PanelLeftClose className="size-5" aria-hidden="true" />
          </button>
        </div>

        <section className="mt-6" aria-labelledby="conversations-heading">
          <h2
            id="conversations-heading"
            className="px-2 text-sm font-semibold text-muted-foreground"
          >
            {t.chat.history}
          </h2>
          {hasConversation ? (
            <div className="mt-2 rounded-xl bg-muted/65 px-3 py-3 text-sm text-foreground">
              <div className="flex items-center gap-2 font-medium">
                <MessageCircleMore
                  className="size-4 text-primary"
                  aria-hidden="true"
                />
                {t.chat.current}
              </div>
              <p className="mt-1 truncate ps-6 text-xs text-muted-foreground">
                {last ? visibleText(last) : null}
              </p>
            </div>
          ) : (
            <p className="mt-2 px-2 text-sm leading-6 text-muted-foreground">
              {t.chat.historyEmpty}
            </p>
          )}
        </section>
      </div>

      <section
        className={cn(
          "min-w-[21rem] border-t border-border/75 px-5 pt-6 pb-8",
          collapsed && "invisible"
        )}
        aria-labelledby="quick-heading"
      >
        <div className="flex items-center gap-2 px-2">
          <Sparkles className="size-5 text-ochre" aria-hidden="true" />
          <h2 id="quick-heading" className="font-heading text-lg font-semibold">
            {t.chat.quick}
          </h2>
        </div>
        <ul className="mt-4 grid gap-2">
          {t.chat.suggestions.map((suggestion, index) => {
            const Icon = QUICK_ICONS[index] ?? CircleHelp
            return (
              <motion.li
                key={suggestion.label}
                initial={reduceMotion ? false : { opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{
                  delay: reduceMotion ? 0 : index * 0.04,
                  duration: 0.2,
                }}
              >
                <button
                  type="button"
                  disabled={pending}
                  onClick={() => void send(suggestion.question)}
                  className="flex min-h-14 w-full items-center gap-3 rounded-2xl border border-border bg-background px-4 text-start text-sm font-medium transition-colors hover:border-primary/35 hover:bg-primary/5 focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-55"
                >
                  <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-teal-500/10 text-teal-700 dark:text-teal-300">
                    <Icon className="size-4" aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">{suggestion.label}</span>
                  <ChevronRight
                    className="size-4 shrink-0 text-primary rtl:rotate-180"
                    aria-hidden="true"
                  />
                </button>
              </motion.li>
            )
          })}
        </ul>
      </section>
    </aside>
  )
}
