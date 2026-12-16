"use client"

import {
  BookOpen,
  CalendarClock,
  Compass,
  FileText,
  PenLine,
} from "lucide-react"

import { useI18n } from "@/components/i18n-provider"
import { cn } from "@/lib/utils"

// One family per kind of source, as on the validated mock-up (SA-62).
const FAMILY: Record<string, { icon: typeof BookOpen; className: string }> = {
  rechercher_formations: {
    icon: BookOpen,
    className: "border-ochre/45 bg-ochre/10 text-ochre-strong",
  },
  conditions_admission: {
    icon: BookOpen,
    className: "border-ochre/45 bg-ochre/10 text-ochre-strong",
  },
  frais_formation: {
    icon: BookOpen,
    className: "border-ochre/45 bg-ochre/10 text-ochre-strong",
  },
  rechercher_documents: {
    icon: FileText,
    className: "border-primary/25 bg-primary/8 text-primary",
  },
  orienter_candidat: {
    icon: Compass,
    className: "border-success/35 bg-success/10 text-success",
  },
  preinscrire: {
    icon: PenLine,
    className: "border-primary/25 bg-muted text-foreground",
  },
  reserver_entretien: {
    icon: CalendarClock,
    className: "border-primary/25 bg-muted text-foreground",
  },
}

/** Where the answer comes from: the agent's tools, one badge per kind of source. */
export function ToolBadges({ tools }: { tools: string[] }) {
  const { t: all } = useI18n()
  const t = all.chat.tools
  const labels = t as unknown as Record<string, string>
  // The three catalogue tools read the same source: one badge.
  const shown = tools.filter(
    (tool, position) =>
      FAMILY[tool] &&
      tools.findIndex((other) => labels[other] === labels[tool]) === position
  )
  if (!shown.length) return null
  return (
    <ul aria-label={t.label} className="mb-2 flex flex-wrap gap-1.5">
      {shown.map((tool) => {
        const { icon: Icon, className } = FAMILY[tool]
        return (
          <li
            key={tool}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold",
              className
            )}
          >
            <Icon className="size-3.5" aria-hidden="true" />
            {labels[tool]}
          </li>
        )
      })}
    </ul>
  )
}
