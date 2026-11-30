import { cookies } from "next/headers"

import {
  DEFAULT_LOCALE,
  getMessages,
  isLocale,
  LOCALE_COOKIE,
  type Locale,
} from "./index"

/** The visitor's language, from the cookie set by the language selector. */
export async function getLocale(): Promise<Locale> {
  const value = (await cookies()).get(LOCALE_COOKIE)?.value
  return isLocale(value) ? value : DEFAULT_LOCALE
}

export async function getI18n() {
  const locale = await getLocale()
  return { locale, t: getMessages(locale) }
}
