"use client"

import { ChevronDown, ExternalLink, Menu, X } from "lucide-react"
import {
  AnimatePresence,
  motion,
  useMotionValueEvent,
  useScroll,
} from "motion/react"
import Image from "next/image"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useEffect, useState } from "react"

import { Brand } from "@/components/brand"
import { useI18n } from "@/components/i18n-provider"
import {
  LanguageMenu,
  PreferencesInline,
  ThemeMenu,
} from "@/components/preferences"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { UserMenu } from "@/components/user-menu"
import { INSTITUTIONS } from "@/lib/institutions"
import { cn } from "@/lib/utils"

const SECTIONS = ["etablissements", "formations", "admission", "faq"]

/** The homepage section currently under the header, for the active nav state. */
function useActiveSection(enabled: boolean): string | null {
  const [active, setActive] = useState<string | null>(null)
  useEffect(() => {
    if (!enabled) return
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) setActive(entry.target.id)
          else
            setActive((current) =>
              current === entry.target.id ? null : current
            )
        }
      },
      { rootMargin: "-45% 0px -50% 0px" }
    )
    for (const id of SECTIONS) {
      const element = document.getElementById(id)
      if (element) observer.observe(element)
    }
    return () => observer.disconnect()
  }, [enabled])
  return enabled ? active : null
}

const LINK =
  "relative flex h-10 items-center gap-1 rounded-md px-3 text-sm font-medium text-white/75 transition-colors hover:text-white focus-visible:ring-2 focus-visible:ring-ochre focus-visible:outline-none aria-expanded:text-white data-[active=true]:text-white"

function ActiveBar() {
  return (
    <motion.span
      layoutId="nav-active"
      aria-hidden="true"
      className="absolute inset-x-3 -bottom-0.5 h-0.5 rounded-full bg-ochre"
      transition={{ type: "spring", stiffness: 420, damping: 34 }}
    />
  )
}

export function SiteHeader() {
  const { t } = useI18n()
  const pathname = usePathname()
  const [scrolled, setScrolled] = useState(false)
  const [open, setOpen] = useState(false)
  const { scrollY } = useScroll()
  useMotionValueEvent(scrollY, "change", (y) => setScrolled(y > 12))
  const section = useActiveSection(pathname === "/")
  const current = pathname === "/" ? (section ?? "home") : pathname

  const programLinks = [
    { href: "/#formations", label: t.nav.allPrograms },
    { href: "/?ecole=IIT#formations", label: `${t.nav.programsOf}IIT` },
    { href: "/?ecole=ISB#formations", label: `${t.nav.programsOf}ISB` },
  ]
  const mobileLinks = [
    { href: "/", label: t.nav.home },
    { href: "/#etablissements", label: t.nav.institutions },
    { href: "/#formations", label: t.nav.programs },
    { href: "/#admission", label: t.nav.admission },
    { href: "/#faq", label: t.nav.faq },
    { href: "/chat", label: t.nav.assistant },
  ]

  return (
    <header
      className={cn(
        "sticky top-0 z-40 bg-deep text-white transition-shadow duration-300",
        scrolled && "shadow-[0_10px_30px_-12px_rgb(3_10_22/75%)]"
      )}
    >
      <div
        className={cn(
          "mx-auto flex w-full max-w-7xl items-center gap-4 px-4 transition-[height] duration-300 sm:px-6",
          scrolled ? "h-16" : "h-[4.5rem]"
        )}
      >
        <Brand />

        <nav aria-label={t.nav.label} className="mx-auto hidden lg:block">
          <ul className="flex items-center">
            <li>
              <Link
                href="/"
                className={LINK}
                data-active={current === "home"}
                aria-current={current === "home" ? "page" : undefined}
              >
                {t.nav.home}
                {current === "home" && <ActiveBar />}
              </Link>
            </li>
            <li>
              <DropdownMenu>
                <DropdownMenuTrigger
                  className={LINK}
                  data-active={current === "etablissements"}
                >
                  {t.nav.institutions}
                  <ChevronDown
                    className="size-3.5 opacity-70 transition-transform in-aria-expanded:rotate-180"
                    aria-hidden="true"
                  />
                  {current === "etablissements" && <ActiveBar />}
                </DropdownMenuTrigger>
                <DropdownMenuContent className="w-auto min-w-80 p-1.5">
                  {INSTITUTIONS.map((institution) => (
                    <DropdownMenuItem
                      key={institution.code}
                      className="gap-3 px-2 py-2"
                      render={
                        <Link href={`/#${institution.code.toLowerCase()}`} />
                      }
                    >
                      <span className="grid h-9 w-12 shrink-0 place-items-center rounded-md bg-white p-1 ring-1 ring-black/5">
                        <Image
                          src={institution.logo}
                          alt=""
                          width={48}
                          height={26}
                          className="h-auto max-h-7 w-auto"
                        />
                      </span>
                      <span className="flex flex-col">
                        <span className="font-medium">{institution.label}</span>
                        <span className="text-xs text-muted-foreground">
                          {t.institutions[institution.code].name}
                        </span>
                      </span>
                    </DropdownMenuItem>
                  ))}
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    className="px-2 py-2"
                    render={
                      <a
                        href="https://nau.tn/nau-group/"
                        target="_blank"
                        rel="noopener noreferrer"
                      />
                    }
                  >
                    <ExternalLink
                      aria-hidden="true"
                      className="text-muted-foreground"
                    />
                    nau.tn
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </li>
            <li>
              <DropdownMenu>
                <DropdownMenuTrigger
                  className={LINK}
                  data-active={current === "formations"}
                >
                  {t.nav.programs}
                  <ChevronDown
                    className="size-3.5 opacity-70 transition-transform in-aria-expanded:rotate-180"
                    aria-hidden="true"
                  />
                  {current === "formations" && <ActiveBar />}
                </DropdownMenuTrigger>
                <DropdownMenuContent className="w-auto min-w-56 p-1.5">
                  {programLinks.map((link) => (
                    <DropdownMenuItem
                      key={link.href}
                      className="px-2 py-2"
                      render={<Link href={link.href} />}
                    >
                      {link.label}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            </li>
            {[
              { id: "admission", label: t.nav.admission },
              { id: "faq", label: t.nav.faq },
            ].map((item) => (
              <li key={item.id}>
                <Link
                  href={`/#${item.id}`}
                  className={LINK}
                  data-active={current === item.id}
                >
                  {item.label}
                  {current === item.id && <ActiveBar />}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="ms-auto flex items-center gap-1 lg:ms-0">
          <div className="hidden items-center sm:flex">
            <LanguageMenu />
            <ThemeMenu />
          </div>
          <span
            aria-hidden="true"
            className="mx-1 hidden h-6 w-px bg-white/15 sm:block"
          />
          <UserMenu />
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={open ? t.nav.closeMenu : t.nav.openMenu}
            className="grid size-10 place-items-center rounded-md hover:bg-white/10 focus-visible:ring-2 focus-visible:ring-ochre focus-visible:outline-none lg:hidden"
          >
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id="mobile-nav"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
            className="overflow-hidden border-t border-white/10 lg:hidden"
          >
            <nav aria-label={t.nav.label} className="px-4 pt-3 sm:px-6">
              <ul className="grid gap-0.5 sm:grid-cols-2">
                {mobileLinks.map((link) => (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      onClick={() => setOpen(false)}
                      className="flex rounded-md px-3 py-2.5 text-[15px] font-medium text-white/85 hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-ochre focus-visible:outline-none"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
            <div className="border-t border-white/10 px-4 py-4 sm:hidden">
              <PreferencesInline />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  )
}
