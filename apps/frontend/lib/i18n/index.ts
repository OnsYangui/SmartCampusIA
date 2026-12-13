import { ar } from "./ar"
import { en } from "./en"
import { fr, type Messages } from "./fr"

export type { Messages }

export const LOCALES = ["fr", "en", "ar"] as const
export type Locale = (typeof LOCALES)[number]
export const DEFAULT_LOCALE: Locale = "fr"
export const LOCALE_COOKIE = "locale"

export const LOCALE_NAMES: Record<Locale, string> = {
  fr: "Français",
  en: "English",
  ar: "العربية",
}

const MESSAGES: Record<Locale, Messages> = { fr, en, ar }

export function isLocale(value: unknown): value is Locale {
  return LOCALES.includes(value as Locale)
}

export function getMessages(locale: Locale): Messages {
  return MESSAGES[locale]
}

export function direction(locale: Locale): "rtl" | "ltr" {
  return locale === "ar" ? "rtl" : "ltr"
}

/** Dates in the visitor's language, with Latin digits in Arabic as on the schools' sites. */
export function formatDate(locale: Locale, date: string): string {
  const tag =
    locale === "ar" ? "ar-TN-u-nu-latn" : locale === "en" ? "en-GB" : "fr-FR"
  return new Intl.DateTimeFormat(tag, { dateStyle: "long" }).format(
    new Date(date)
  )
}

/** An amount in the visitor's language (Tunisian dinar: up to 3 decimals, none when round). */
export function formatAmount(
  locale: Locale,
  amount: string,
  currency: string
): string {
  const tag =
    locale === "ar" ? "ar-TN-u-nu-latn" : locale === "en" ? "en-GB" : "fr-FR"
  try {
    return new Intl.NumberFormat(tag, {
      style: "currency",
      currency,
      minimumFractionDigits: 0,
      maximumFractionDigits: 3,
    }).format(Number(amount))
  } catch {
    return `${amount} ${currency}`
  }
}
