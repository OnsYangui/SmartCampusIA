"use client"

import {
  Activity,
  CalendarClock,
  FileText,
  Globe,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  MessagesSquare,
  Users,
  type LucideIcon,
} from "lucide-react"
import Image from "next/image"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"

import { useAuth } from "@/components/auth-provider"
import { ThemeMenu } from "@/components/preferences"
import { ROLE_LABELS, type Role } from "@/lib/auth"
import { cn } from "@/lib/utils"

type NavItem = {
  href: string
  label: string
  icon: LucideIcon
  roles: Role[]
  /** Also active on the sub-pages (/catalogue/<id>). */
  prefix?: boolean
}

const STAFF: Role[] = ["academic_manager", "interview_manager", "admin"]

const NAV: NavItem[] = [
  {
    href: "/dashboard",
    label: "Tableau de bord",
    icon: LayoutDashboard,
    roles: ["academic_manager", "admin"],
  },
  {
    href: "/dashboard/assistant",
    label: "Suivi de l'assistant",
    icon: Activity,
    roles: ["academic_manager", "admin"],
  },
  {
    href: "/documents",
    label: "Documents officiels",
    icon: FileText,
    roles: ["academic_manager", "admin"],
  },
  {
    href: "/catalogue",
    label: "Formations et tarifs",
    icon: GraduationCap,
    roles: ["academic_manager", "admin"],
    prefix: true,
  },
  {
    href: "/suivi-candidats",
    label: "Suivi des candidats",
    icon: Users,
    roles: ["academic_manager"],
    prefix: true,
  },
  {
    href: "/entretiens",
    label: "Entretiens",
    icon: CalendarClock,
    roles: ["interview_manager"],
  },
  { href: "/chat", label: "Assistant", icon: MessagesSquare, roles: STAFF },
  { href: "/", label: "Site public", icon: Globe, roles: STAFF },
]

function isActive(pathname: string, item: NavItem): boolean {
  return (
    pathname === item.href ||
    (!!item.prefix && pathname.startsWith(`${item.href}/`))
  )
}

/** Navy navigation of the staff spaces, the same identity as the public site header. */
export function StaffShell({
  title,
  description,
  actions,
  children,
}: {
  /** Omit to let the page draw its own header and <main> (the admin dashboard does). */
  title?: string
  description?: string
  actions?: React.ReactNode
  children: React.ReactNode
}) {
  const { user, signOut } = useAuth()
  const pathname = usePathname()
  const router = useRouter()
  if (!user) return null

  const items = NAV.filter((item) => item.roles.includes(user.role))

  async function leave() {
    await signOut()
    router.replace("/login")
  }

  return (
    <div className="flex min-h-svh bg-background text-foreground">
      <aside className="sticky top-0 hidden h-svh w-68 shrink-0 flex-col overflow-hidden bg-deep text-deep-foreground lg:flex">
        <span
          aria-hidden="true"
          className="pointer-events-none absolute -top-36 -right-44 size-80 rounded-full border border-ochre/25"
        />
        <span
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -right-32 size-56 rounded-full border border-ochre/20"
        />
        <Link
          href="/"
          className="relative mx-5 mt-6 rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ochre"
        >
          <Image
            src="/brand/nau-white.png"
            alt="North American Private University, Sfax"
            width={600}
            height={145}
            priority
            className="h-9 w-auto"
          />
        </Link>
        <span className="relative mx-5 mt-2.5 mb-8 text-xs font-semibold tracking-[0.08em] text-ochre uppercase">
          Espace équipe
        </span>

        <nav
          aria-label="Espace personnel"
          className="relative flex flex-col gap-1 px-3"
        >
          {items.map((item) => {
            const active = isActive(pathname, item)
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-white/70 transition-all hover:bg-white/8 hover:pl-5 hover:text-white focus-visible:outline-2 focus-visible:outline-ochre",
                  active && "bg-white/10 text-white"
                )}
              >
                {active && (
                  <span
                    aria-hidden="true"
                    className="absolute inset-y-2 left-0 w-0.75 rounded-full bg-ochre"
                  />
                )}
                <item.icon className="size-4.5" aria-hidden="true" />
                {item.label}
              </Link>
            )
          })}
        </nav>

        <div className="relative mt-auto flex flex-col gap-3 border-t border-white/10 p-4">
          <div className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="flex size-9 shrink-0 items-center justify-center rounded-full bg-ochre text-xs font-bold text-deep"
            >
              {user.email.slice(0, 2).toUpperCase()}
            </span>
            <div className="flex min-w-0 flex-1 flex-col">
              <span className="truncate text-sm font-semibold">
                {ROLE_LABELS[user.role]}
              </span>
              <span className="truncate text-xs text-white/60">
                {user.email}
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={leave}
              className="flex flex-1 items-center justify-center gap-2 rounded-lg border border-white/15 px-3 py-2 text-sm font-medium text-white/80 transition-colors hover:bg-white/8 hover:text-white focus-visible:outline-2 focus-visible:outline-ochre"
            >
              <LogOut className="size-4" aria-hidden="true" />
              Se déconnecter
            </button>
            <ThemeMenu />
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Small screens: the same navigation as a top bar. */}
        <header className="sticky top-0 z-20 bg-deep text-deep-foreground lg:hidden">
          <div className="flex items-center justify-between gap-3 px-4 py-3">
            <Link href="/" className="rounded-md">
              <Image
                src="/brand/nau-white.png"
                alt="North American Private University, Sfax"
                width={600}
                height={145}
                className="h-7 w-auto"
              />
            </Link>
            <div className="flex items-center gap-1">
              <ThemeMenu />
              <button
                type="button"
                onClick={leave}
                aria-label="Se déconnecter"
                className="flex size-9 items-center justify-center rounded-md text-white/80 hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-ochre"
              >
                <LogOut className="size-4" aria-hidden="true" />
              </button>
            </div>
          </div>
          <nav
            aria-label="Espace personnel"
            className="flex gap-1 overflow-x-auto px-3 pb-2"
          >
            {items.map((item) => {
              const active = isActive(pathname, item)
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex shrink-0 items-center gap-2 rounded-md px-3 py-1.5 text-sm text-white/70",
                    active &&
                      "bg-white/10 font-medium text-white shadow-[inset_0_-2px_0_var(--ochre)]"
                  )}
                >
                  <item.icon className="size-4" aria-hidden="true" />
                  {item.label}
                </Link>
              )
            })}
          </nav>
        </header>

        {title === undefined ? (
          children
        ) : (
          <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-8 px-4 py-8 sm:px-6 lg:px-10 lg:py-10">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="flex flex-col gap-1.5">
                <h1 className="font-heading text-3xl font-semibold tracking-tight text-primary dark:text-foreground">
                  {title}
                </h1>
                {description && (
                  <p className="max-w-2xl text-[15px] text-muted-foreground">
                    {description}
                  </p>
                )}
              </div>
              {actions && <div className="flex gap-2">{actions}</div>}
            </div>
            {children}
          </main>
        )}
      </div>
    </div>
  )
}
