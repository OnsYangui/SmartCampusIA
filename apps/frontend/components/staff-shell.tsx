"use client"

import {
  FileText,
  Globe,
  LayoutDashboard,
  LogOut,
  MessagesSquare,
} from "lucide-react"
import NextLink from "next/link"
import { usePathname, useRouter } from "next/navigation"

import { useAuth } from "@/components/auth-provider"
import { Brand } from "@/components/brand"
import { ROLE_LABELS, type Role } from "@/lib/auth"
import { cn } from "@/lib/utils"

const LINKS: {
  href: string
  label: string
  icon: typeof FileText
  roles: Role[]
}[] = [
  { href: "/dashboard", label: "Tableau de bord", icon: LayoutDashboard, roles: ["academic_manager", "admin"] },
  { href: "/documents", label: "Documents officiels", icon: FileText, roles: ["academic_manager", "admin"] },
  { href: "/chat", label: "Assistant", icon: MessagesSquare, roles: ["academic_manager", "interview_manager", "admin"] },
  { href: "/", label: "Site public", icon: Globe, roles: ["academic_manager", "interview_manager", "admin"] },
]

export function StaffShell({ children }: { children: React.ReactNode }) {
  const { user, signOut } = useAuth()
  const router = useRouter()
  const pathname = usePathname()
  if (!user) return null

  const links = LINKS.filter((link) => link.roles.includes(user.role))

  return (
    <div className="flex min-h-svh flex-col bg-background text-foreground md:flex-row">
      <aside className="relative flex shrink-0 flex-col gap-6 overflow-hidden bg-deep px-4 py-5 text-deep-foreground md:sticky md:top-0 md:h-svh md:w-72 md:gap-8 md:py-7">
        <span aria-hidden="true" className="pointer-events-none absolute -top-36 -right-44 size-80 rounded-full border border-ochre/25" />
        <span aria-hidden="true" className="pointer-events-none absolute -top-24 -right-32 size-56 rounded-full border border-ochre/20" />
        <div className="relative flex flex-col gap-2.5 px-2">
          <Brand />
          <span className="text-xs font-semibold tracking-[0.08em] text-ochre uppercase">Espace équipe</span>
        </div>

        <nav aria-label="Espace équipe" className="relative flex gap-1 overflow-x-auto text-sm font-medium md:flex-col">
          {links.map(({ href, label, icon: Icon }) => {
            const active = pathname === href
            return (
              <NextLink
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex min-h-11 shrink-0 items-center gap-3 rounded-lg px-3.5 transition-all duration-200",
                  active
                    ? "bg-white/10 font-semibold text-white shadow-[inset_3px_0_0_var(--ochre)]"
                    : "text-deep-foreground/75 hover:bg-white/5 hover:text-white md:hover:pl-5"
                )}
              >
                <Icon aria-hidden="true" className="size-[18px]" />
                {label}
              </NextLink>
            )
          })}
        </nav>

        <div className="relative mt-auto hidden items-center gap-3 rounded-xl border border-white/10 bg-white/5 p-3 md:flex">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-ochre text-xs font-semibold text-deep">
            {user.email.slice(0, 2).toUpperCase()}
          </span>
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="truncate text-[13px] font-semibold">{ROLE_LABELS[user.role]}</span>
            <span className="truncate text-xs text-deep-foreground/70">{user.email}</span>
          </span>
          <button
            type="button"
            aria-label="Se déconnecter"
            title="Se déconnecter"
            onClick={async () => {
              await signOut()
              router.replace("/login")
            }}
            className="flex size-9 shrink-0 items-center justify-center rounded-lg text-deep-foreground/75 transition-colors hover:bg-white/10 hover:text-white"
          >
            <LogOut aria-hidden="true" className="size-[18px]" />
          </button>
        </div>
      </aside>
      {children}
    </div>
  )
}