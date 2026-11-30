"use client"

import { createContext, useContext } from "react"

import { getMessages, type Locale, type Messages } from "@/lib/i18n"

const I18nContext = createContext<{ locale: Locale; t: Messages } | null>(null)

export function I18nProvider({
  locale,
  children,
}: {
  locale: Locale
  children: React.ReactNode
}) {
  return (
    <I18nContext.Provider value={{ locale, t: getMessages(locale) }}>
      {children}
    </I18nContext.Provider>
  )
}

export function useI18n() {
  const context = useContext(I18nContext)
  if (!context) throw new Error("useI18n must be used inside <I18nProvider>")
  return context
}
