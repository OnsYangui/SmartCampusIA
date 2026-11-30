"use client"

import { Mail, MapPin, Phone } from "lucide-react"
import Link from "next/link"

import { Brand } from "@/components/brand"
import { useI18n } from "@/components/i18n-provider"
import { GROUP, INSTITUTIONS, SOCIAL_LINKS } from "@/lib/institutions"

// Simple Icons paths (CC0), 24×24.
const ICONS: Record<(typeof SOCIAL_LINKS)[number]["network"], string> = {
  Facebook:
    "M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z",
  Instagram:
    "M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069ZM12 0C8.741 0 8.333.014 7.053.072 2.695.272.273 2.69.073 7.052.014 8.333 0 8.741 0 12c0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98C8.333 23.986 8.741 24 12 24c3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98C15.668.014 15.259 0 12 0Zm0 5.838a6.162 6.162 0 1 0 0 12.324 6.162 6.162 0 0 0 0-12.324ZM12 16a4 4 0 1 1 0-8 4 4 0 0 1 0 8Zm6.406-11.845a1.44 1.44 0 1 0 0 2.881 1.44 1.44 0 0 0 0-2.881Z",
  X: "M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z",
}

const HEADING = "font-heading text-sm font-semibold text-ochre"
const LINK =
  "text-deep-foreground/75 transition-colors hover:text-white focus-visible:text-white"

export function SiteFooter() {
  const { t } = useI18n()
  const orientation = [
    { href: "/#formations", label: t.nav.programs },
    { href: "/#admission", label: t.nav.admission },
    { href: "/#faq", label: t.nav.faq },
    { href: "/chat", label: t.nav.assistant },
  ]

  return (
    <footer className="bg-deep text-deep-foreground">
      <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-2 lg:grid-cols-[1.4fr_1fr_0.8fr_1.2fr] lg:gap-12">
        <div className="flex flex-col gap-5">
          <Brand />
          <p className="max-w-xs text-sm leading-6 text-deep-foreground/70">
            {t.footer.description}
          </p>
          <ul className="flex gap-2" aria-label={t.footer.social}>
            {SOCIAL_LINKS.map((social) => (
              <li key={social.network}>
                <a
                  href={social.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={social.network}
                  className="grid size-9 place-items-center rounded-full bg-white/8 text-deep-foreground/80 ring-1 ring-white/10 transition-colors hover:bg-ochre hover:text-deep focus-visible:ring-2 focus-visible:ring-ochre focus-visible:outline-none"
                >
                  <svg
                    viewBox="0 0 24 24"
                    className="size-4"
                    fill="currentColor"
                    aria-hidden="true"
                  >
                    <path d={ICONS[social.network]} />
                  </svg>
                </a>
              </li>
            ))}
          </ul>
        </div>

        <nav aria-labelledby="footer-institutions">
          <h2 id="footer-institutions" className={HEADING}>
            {t.footer.institutions}
          </h2>
          <ul className="mt-4 flex flex-col gap-2.5 text-sm">
            {INSTITUTIONS.map((institution) => (
              <li key={institution.code}>
                <a
                  href={institution.website}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={LINK}
                >
                  {t.institutions[institution.code].name}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <nav aria-labelledby="footer-orientation">
          <h2 id="footer-orientation" className={HEADING}>
            {t.footer.orientation}
          </h2>
          <ul className="mt-4 flex flex-col gap-2.5 text-sm">
            {orientation.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className={LINK}>
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <address className="not-italic">
          <h2 className={HEADING}>{t.footer.contact}</h2>
          <ul className="mt-4 flex flex-col gap-3 text-sm">
            <li className="flex gap-2.5 text-deep-foreground/75">
              <MapPin
                className="mt-0.5 size-4 shrink-0 text-ochre"
                aria-hidden="true"
              />
              <span>
                {t.footer.address.map((line) => (
                  <span key={line} className="block">
                    {line}
                  </span>
                ))}
              </span>
            </li>
            <li className="flex gap-2.5">
              <Phone
                className="mt-0.5 size-4 shrink-0 text-ochre"
                aria-hidden="true"
              />
              <a
                href={`tel:${GROUP.phone.replaceAll(" ", "")}`}
                dir="ltr"
                className={LINK}
              >
                {GROUP.phone}
              </a>
            </li>
            <li className="flex gap-2.5">
              <Mail
                className="mt-0.5 size-4 shrink-0 text-ochre"
                aria-hidden="true"
              />
              <a href={`mailto:${GROUP.email}`} className={LINK}>
                {GROUP.email}
              </a>
            </li>
          </ul>
        </address>
      </div>

      <div className="border-t border-white/10">
        <div className="mx-auto flex w-full max-w-7xl flex-col gap-3 px-4 py-6 text-xs text-deep-foreground/60 sm:px-6 md:flex-row md:items-center md:justify-between">
          <p>
            © {new Date().getFullYear()} {t.footer.rights}
          </p>
          <ul className="flex flex-wrap gap-x-5 gap-y-2">
            <li>
              <Link
                href="/confidentialite"
                className="hover:text-white hover:underline"
              >
                {t.footer.privacy}
              </Link>
            </li>
            <li>
              <a
                href={GROUP.website}
                target="_blank"
                rel="noopener noreferrer"
                className="hover:text-white hover:underline"
              >
                nau.tn
              </a>
            </li>
          </ul>
        </div>
      </div>
    </footer>
  )
}
