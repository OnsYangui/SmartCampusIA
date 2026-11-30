"use client"

import { Maximize2, MessageCircle, Minus } from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useEffect, useRef } from "react"

import { ChatPanel } from "@/components/chat/chat-panel"
import { useChat } from "@/components/chat/chat-provider"
import { useI18n } from "@/components/i18n-provider"

const ICON_BUTTON =
  "grid size-9 place-items-center rounded-lg text-white/80 transition-colors hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-ochre focus-visible:outline-none"

/**
 * Floating view of the shared conversation: a panel on larger screens, a full-screen sheet on
 * phones. Hidden on /chat, which shows the same conversation.
 */
export function ChatWidget() {
  const pathname = usePathname()
  const { t } = useI18n()
  const { widgetOpen: open, setWidgetOpen: setOpen } = useChat()
  const launcher = useRef<HTMLButtonElement>(null)

  // On phones the sheet covers the page: keep the page behind it from scrolling.
  useEffect(() => {
    if (!open || !window.matchMedia("(max-width: 639px)").matches) return
    const previous = document.body.style.overflow
    document.body.style.overflow = "hidden"
    return () => {
      document.body.style.overflow = previous
    }
  }, [open])

  if (pathname === "/chat") return null

  function close() {
    setOpen(false)
    launcher.current?.focus()
  }

  return (
    <>
      <AnimatePresence>
        {open && (
          <motion.section
            id="chat-widget"
            role="dialog"
            aria-label={t.chat.title}
            initial={{ opacity: 0, y: 24, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 24, scale: 0.97 }}
            transition={{ type: "spring", stiffness: 360, damping: 32 }}
            onKeyDown={(event) => event.key === "Escape" && close()}
            className="fixed inset-0 z-50 flex origin-bottom flex-col overflow-hidden bg-background sm:inset-auto sm:end-6 sm:bottom-24 sm:h-[min(36rem,calc(100svh-8rem))] sm:w-[25rem] sm:origin-bottom-right sm:rounded-3xl sm:border sm:shadow-[0_30px_70px_-24px_rgb(10_35_66/55%)] rtl:sm:origin-bottom-left"
          >
            <header className="flex items-center gap-3 bg-deep px-4 pt-[max(0.75rem,env(safe-area-inset-top))] pb-3 text-white">
              <span className="grid size-10 place-items-center rounded-full bg-ochre text-deep">
                <MessageCircle className="size-5" aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-heading font-semibold">
                  {t.chat.title}
                </p>
                <p className="truncate text-xs text-white/65">
                  {t.chat.subtitle}
                </p>
              </div>
              <Link
                href="/chat"
                onClick={() => setOpen(false)}
                aria-label={t.chat.fullscreen}
                title={t.chat.fullscreen}
                className={ICON_BUTTON}
              >
                <Maximize2 className="size-4" aria-hidden="true" />
              </Link>
              <button
                type="button"
                onClick={close}
                aria-label={t.chat.minimize}
                title={t.chat.close}
                className={ICON_BUTTON}
              >
                <Minus className="size-5" aria-hidden="true" />
              </button>
            </header>
            <ChatPanel
              className="flex-1 pb-[env(safe-area-inset-bottom)]"
              autoFocus
            />
          </motion.section>
        )}
      </AnimatePresence>

      <motion.button
        ref={launcher}
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls="chat-widget"
        aria-label={open ? t.chat.minimize : t.chat.open}
        initial={false}
        animate={{ opacity: 1, scale: 1 }}
        whileHover={{ y: -2 }}
        whileTap={{ scale: 0.96 }}
        className="fixed end-4 bottom-4 z-50 flex h-14 items-center gap-2.5 rounded-full bg-deep ps-2 pe-5 text-sm font-semibold text-white shadow-[0_14px_34px_-10px_rgb(10_35_66/65%)] ring-1 ring-white/10 focus-visible:ring-3 focus-visible:ring-ochre focus-visible:outline-none data-[open=true]:max-sm:hidden sm:end-6 sm:bottom-6"
        data-open={open}
      >
        <span className="grid size-10 place-items-center rounded-full bg-ochre text-deep">
          <AnimatePresence mode="wait" initial={false}>
            <motion.span
              key={open ? "close" : "open"}
              initial={{ rotate: -90, opacity: 0 }}
              animate={{ rotate: 0, opacity: 1 }}
              exit={{ rotate: 90, opacity: 0 }}
              transition={{ duration: 0.18 }}
            >
              {open ? (
                <Minus className="size-5" aria-hidden="true" />
              ) : (
                <MessageCircle className="size-5" aria-hidden="true" />
              )}
            </motion.span>
          </AnimatePresence>
        </span>
        <span aria-hidden="true">{open ? t.chat.close : t.chat.open}</span>
      </motion.button>
    </>
  )
}
