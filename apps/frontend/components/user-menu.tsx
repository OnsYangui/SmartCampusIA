"use client"

import { LogOut } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"

import { useAuth } from "@/components/auth-provider"
import { useI18n } from "@/components/i18n-provider"
import { Button } from "@/components/ui/button"
import { HOME_BY_ROLE, ROLE_LABELS } from "@/lib/auth"

/** Account actions for the navy site header. */
export function UserMenu() {
  const { user, loading, signOut } = useAuth()
  const router = useRouter()
  const { t } = useI18n()

  // Same footprint as the sign-in button, so the header does not shift once the session is known.
  if (loading) return <span aria-hidden="true" className="h-9 w-28" />

  if (!user) {
    return (
      <Button
        variant="light"
        size="lg"
        className="px-4"
        nativeButton={false}
        render={<Link href="/login" />}
      >
        {t.account.signIn}
      </Button>
    )
  }

  return (
    <>
      <Button
        variant="light"
        size="lg"
        className="px-4"
        title={`${user.email}, ${ROLE_LABELS[user.role]}`}
        nativeButton={false}
        render={<Link href={HOME_BY_ROLE[user.role]} />}
      >
        {t.account.mySpace}
      </Button>
      <Button
        variant="on-dark"
        size="lg"
        className="px-3 sm:px-4"
        aria-label={t.account.signOut}
        onClick={async () => {
          await signOut()
          router.refresh()
        }}
      >
        <LogOut aria-hidden="true" />
        <span className="hidden sm:inline">{t.account.signOut}</span>
      </Button>
    </>
  )
}
