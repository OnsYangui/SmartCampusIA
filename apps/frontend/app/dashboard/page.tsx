import type { Metadata } from "next"

import { RequireRole } from "@/components/require-role"
import { StaffDashboard } from "@/components/staff-dashboard"

export const metadata: Metadata = { title: "Tableau de bord" }

export default function DashboardPage() {
  // Statistics are for the academic managers and the administrators.
  return (
    <RequireRole roles={["academic_manager", "admin"]}>
      <StaffDashboard />
    </RequireRole>
  )
}
