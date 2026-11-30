"use client"

import {
  ArrowRight,
  CircleCheck,
  ClipboardCheck,
  GraduationCap,
  MessagesSquare,
  Route,
} from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import Link from "next/link"
import { useRef, useState } from "react"

import { useI18n } from "@/components/i18n-provider"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

// Same order as messages.features.items.
const FEATURES = [
  { icon: MessagesSquare, href: "/chat" },
  { icon: GraduationCap, href: "/#formations" },
  { icon: ClipboardCheck, href: "/#admission" },
  { icon: Route, href: "/login" },
]

/** Tabs (WAI-ARIA pattern: arrow keys move between tabs) with one animated detail panel. */
export function FeatureShowcase() {
  const { t } = useI18n()
  const [active, setActive] = useState(0)
  const tabs = useRef<(HTMLButtonElement | null)[]>([])
  const item = t.features.items[active]
  const Icon = FEATURES[active].icon

  function onKeyDown(event: React.KeyboardEvent) {
    const rtl = document.documentElement.dir === "rtl"
    const step = {
      ArrowDown: 1,
      ArrowRight: rtl ? -1 : 1,
      ArrowUp: -1,
      ArrowLeft: rtl ? 1 : -1,
    }[event.key]
    if (!step) return
    event.preventDefault()
    const next = (active + step + FEATURES.length) % FEATURES.length
    setActive(next)
    tabs.current[next]?.focus()
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:gap-8">
      <div
        role="tablist"
        aria-orientation="vertical"
        onKeyDown={onKeyDown}
        className="-mx-4 flex snap-x gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:flex-col lg:overflow-visible lg:px-0"
      >
        {t.features.items.map((feature, index) => {
          const FeatureIcon = FEATURES[index].icon
          const selected = index === active
          return (
            <button
              key={feature.title}
              ref={(element) => {
                tabs.current[index] = element
              }}
              type="button"
              role="tab"
              id={`feature-tab-${index}`}
              aria-selected={selected}
              aria-controls="feature-panel"
              tabIndex={selected ? 0 : -1}
              onClick={() => setActive(index)}
              className={cn(
                "relative flex min-w-64 shrink-0 snap-start items-start gap-4 rounded-2xl border p-4 text-start transition-colors focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none lg:min-w-0 lg:p-5",
                selected
                  ? "border-transparent text-white"
                  : "bg-card hover:border-ochre/50"
              )}
            >
              {selected && (
                <motion.span
                  layoutId="feature-active"
                  aria-hidden="true"
                  className="absolute inset-0 -z-0 rounded-2xl bg-deep shadow-[0_18px_40px_-22px_rgb(10_35_66/70%)] ring-1 ring-ochre/40"
                  transition={{ type: "spring", stiffness: 380, damping: 34 }}
                />
              )}
              <span
                className={cn(
                  "relative grid size-11 shrink-0 place-items-center rounded-xl transition-colors",
                  selected ? "bg-ochre text-deep" : "bg-secondary text-primary"
                )}
              >
                <FeatureIcon className="size-5" aria-hidden="true" />
              </span>
              <span className="relative flex flex-col gap-1">
                <span className="font-heading text-base font-semibold">
                  {feature.title}
                </span>
                <span
                  className={cn(
                    "text-sm leading-5",
                    selected ? "text-white/70" : "text-muted-foreground"
                  )}
                >
                  {feature.text}
                </span>
              </span>
            </button>
          )
        })}
      </div>

      <div
        id="feature-panel"
        role="tabpanel"
        aria-labelledby={`feature-tab-${active}`}
        className="relative overflow-hidden rounded-3xl border bg-card p-7 sm:p-10"
      >
        <span
          aria-hidden="true"
          className="pointer-events-none absolute -end-16 -top-16 size-64 rounded-full border-[28px] border-ochre/10"
        />
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={active}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
            className="relative flex h-full flex-col gap-6"
          >
            <span className="grid size-16 place-items-center rounded-2xl bg-deep text-ochre shadow-[0_14px_30px_-16px_rgb(10_35_66/80%)]">
              <Icon className="size-8" aria-hidden="true" />
            </span>
            <div>
              <h3 className="font-heading text-2xl font-semibold tracking-tight sm:text-3xl">
                {item.title}
              </h3>
              <p className="mt-2 max-w-md leading-7 text-muted-foreground">
                {item.text}
              </p>
            </div>
            <ul className="flex flex-col gap-3">
              {item.points.map((point, index) => (
                <motion.li
                  key={point}
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.08 * index + 0.1 }}
                  className="flex items-start gap-3"
                >
                  <CircleCheck
                    className="mt-0.5 size-5 shrink-0 text-ochre"
                    aria-hidden="true"
                  />
                  <span>{point}</span>
                </motion.li>
              ))}
            </ul>
            <Button
              variant="gold"
              size="xl"
              className="mt-auto self-start"
              nativeButton={false}
              render={<Link href={FEATURES[active].href} />}
            >
              {item.action}
              <ArrowRight className="rtl:rotate-180" aria-hidden="true" />
            </Button>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  )
}
