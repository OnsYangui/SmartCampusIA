import type { Metadata } from "next"
import { redirect } from "next/navigation"

export const metadata: Metadata = {
  title: { absolute: "Formations | Groupe NAU" },
  description:
    "Explorez les formations publiées par les établissements du Groupe NAU à Sfax.",
}

export default function FormationsPage() {
  redirect("/#formations")
}
