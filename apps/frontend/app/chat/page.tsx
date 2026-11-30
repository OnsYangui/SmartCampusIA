import type { Metadata } from "next"

import { OrientationWorkspace } from "@/components/chat/orientation-workspace"
import { SiteHeader } from "@/components/site-header"
import { getI18n } from "@/lib/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  return {
    title: "Assistant d'orientation",
    description:
      "Posez vos questions sur les formations et l’admission auprès du Groupe NAU à Sfax.",
  }
}

export default async function ChatPage() {
  const { t } = await getI18n()
  return (
    <div className="flex h-dvh flex-col">
      <SiteHeader />
      <main id="main-content" className="min-h-0 flex-1 overflow-hidden">
        <OrientationWorkspace
          title={t.chat.title}
          description={t.chat.pageText}
        />
      </main>
    </div>
  )
}
