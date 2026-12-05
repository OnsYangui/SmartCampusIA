import type { Metadata } from "next"

import { DashboardView } from "@/components/dashboard-view"
import { RequireRole } from "@/components/require-role"
import { StaffShell } from "@/components/staff-shell"

export const metadata: Metadata = { title: "Tableau de bord" }

export default function DashboardPage() {
  return (
    <RequireRole roles={["academic_manager", "admin"]}>
      <StaffShell>
        <DashboardView />
      </StaffShell>
    </RequireRole>
  )
}