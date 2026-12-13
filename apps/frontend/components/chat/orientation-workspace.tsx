"use client"

import { Menu, Sparkles } from "lucide-react"
import { AnimatePresence, motion, useReducedMotion } from "motion/react"
import { useState } from "react"

import { ChatPanel } from "@/components/chat/chat-panel"
import { OrientationSidebar } from "@/components/chat/orientation-sidebar"
import { useI18n } from "@/components/i18n-provider"

export function OrientationWorkspace({
  title,
  description,
}: {
  title: string
  description: string
}) {
  const { t } = useI18n()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const reduceMotion = useReducedMotion()

  return (
    <div className="relative flex h-full min-h-0 overflow-hidden bg-[radial-gradient(circle_at_88%_0%,rgb(219_234_254/.72),transparent_28rem)] dark:bg-none">
      <div className="hidden lg:block">
        <OrientationSidebar
          collapsed={collapsed}
          onToggle={() => setCollapsed(true)}
        />
      </div>
      {collapsed && (
        <button
          type="button"
          onClick={() => setCollapsed(false)}
          className="absolute start-4 top-4 z-20 grid size-11 place-items-center rounded-xl border border-border bg-card text-primary shadow-sm transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none"
        >
          <Menu className="size-5" aria-hidden="true" />
          <span className="sr-only">{t.chat.expand}</span>
        </button>
      )}

      <AnimatePresence>
        {drawerOpen && (
          <>
            <motion.button
              type="button"
              aria-label={t.chat.closeMenu}
              className="fixed inset-0 z-50 bg-deep/45 lg:hidden"
              initial={reduceMotion ? false : { opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setDrawerOpen(false)}
            />
            <motion.div
              className="fixed inset-y-0 start-0 z-[60] lg:hidden"
              initial={reduceMotion ? false : { x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", damping: 30, stiffness: 330 }}
            >
              <OrientationSidebar
                collapsed={false}
                onToggle={() => setDrawerOpen(false)}
              />
            </motion.div>
          </>
        )}
      </AnimatePresence>

      <section className="flex min-w-0 flex-1 flex-col">
        <header className="relative shrink-0 overflow-hidden border-b border-border/70 bg-card/75 px-4 py-3 backdrop-blur sm:px-10 sm:py-3.5">
          <div
            className="absolute inset-y-0 end-0 hidden w-[30rem] bg-[url('/brand/campus-nau.webp')] bg-cover bg-center opacity-[.13] mix-blend-multiply md:block dark:mix-blend-screen"
            aria-hidden="true"
          />
          <div className="relative flex max-w-3xl items-center gap-3">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="grid size-11 shrink-0 place-items-center rounded-xl border border-border bg-background text-primary focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none lg:hidden"
            >
              <Menu className="size-5" aria-hidden="true" />
              <span className="sr-only">{t.chat.openMenu}</span>
            </button>
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-ochre/20 text-deep shadow-sm">
              <Sparkles className="size-5" aria-hidden="true" />
            </span>
            <div className="min-w-0 border-s-2 border-ochre ps-3">
              <h1 className="font-heading text-xl font-bold tracking-tight text-deep sm:text-2xl dark:text-foreground">
                {title}
              </h1>
              <p
                title={description}
                className="max-w-2xl truncate text-xs leading-5 text-muted-foreground sm:text-sm"
              >
                {description}
              </p>
            </div>
          </div>
        </header>
        <ChatPanel autoFocus className="min-h-0 flex-1" />
      </section>
    </div>
  )
}
