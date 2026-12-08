import type { Metadata } from "next"

import { AssistantStats } from "@/components/assistant-stats"
import { RequireRole } from "@/components/require-role"

export const metadata: Metadata = { title: "Suivi de l'assistant" }

export default function AssistantStatsPage() {
  return (
    <RequireRole roles={["academic_manager", "admin"]}>
      <AssistantStats />
    </RequireRole>
  )
}
