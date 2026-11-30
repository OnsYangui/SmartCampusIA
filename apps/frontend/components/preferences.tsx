"use client"

import { Check, Languages, Monitor, Moon, Sun } from "lucide-react"
import { useRouter } from "next/navigation"
import { useTheme } from "next-themes"
import { useTransition } from "react"

import { useI18n } from "@/components/i18n-provider"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { LOCALE_NAMES, LOCALES, type Locale } from "@/lib/i18n"
import { setLocale } from "@/lib/i18n/actions"
import { cn } from "@/lib/utils"

const THEMES = [
  { value: "light", icon: Sun },
  { value: "dark", icon: Moon },
  { value: "system", icon: Monitor },
] as const

const TRIGGER =
  "inline-flex h-9 items-center gap-1.5 rounded-md px-2.5 text-sm font-medium text-white/80 transition-colors hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-ochre focus-visible:outline-none aria-expanded:bg-white/10 aria-expanded:text-white disabled:opacity-60"

function useLocaleSwitch() {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  const change = (locale: Locale) =>
    startTransition(async () => {
      await setLocale(locale)
      router.refresh()
    })
  return { pending, change }
}

export function LanguageMenu() {
  const { locale, t } = useI18n()
  const { pending, change } = useLocaleSwitch()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className={TRIGGER}
        aria-label={t.prefs.language}
        disabled={pending}
      >
        <Languages className="size-4" aria-hidden="true" />
        <span className="uppercase">{locale}</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-40">
        <DropdownMenuRadioGroup
          value={locale}
          onValueChange={(value) => change(value as Locale)}
        >
          <DropdownMenuLabel>{t.prefs.language}</DropdownMenuLabel>
          {LOCALES.map((item) => (
            <DropdownMenuRadioItem
              key={item}
              value={item}
              lang={item}
              className="py-1.5"
            >
              {LOCALE_NAMES[item]}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function ThemeMenu() {
  const { t } = useI18n()
  const { theme, setTheme } = useTheme()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={TRIGGER} aria-label={t.prefs.theme}>
        <Sun className="size-4 dark:hidden" aria-hidden="true" />
        <Moon className="hidden size-4 dark:block" aria-hidden="true" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-40">
        <DropdownMenuRadioGroup
          value={theme}
          onValueChange={(value) => setTheme(value as string)}
        >
          <DropdownMenuLabel>{t.prefs.theme}</DropdownMenuLabel>
          {THEMES.map((item) => (
            <DropdownMenuRadioItem
              key={item.value}
              value={item.value}
              className="py-1.5"
            >
              <item.icon aria-hidden="true" />
              {t.prefs[item.value]}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

const SEGMENT =
  "flex flex-1 items-center justify-center gap-1.5 rounded-md px-2 py-2 text-sm font-medium text-white/75 transition-colors hover:text-white aria-pressed:bg-white aria-pressed:text-deep focus-visible:ring-2 focus-visible:ring-ochre focus-visible:outline-none"

/** Both preferences as segmented buttons, for the mobile menu. */
export function PreferencesInline() {
  const { locale, t } = useI18n()
  const { pending, change } = useLocaleSwitch()
  const { theme, setTheme } = useTheme()
  return (
    <div className="flex flex-col gap-3">
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-xs font-medium text-white/60">
          {t.prefs.language}
        </legend>
        <div className="flex gap-1 rounded-lg bg-white/8 p-1">
          {LOCALES.map((item) => (
            <button
              key={item}
              type="button"
              lang={item}
              disabled={pending}
              aria-pressed={locale === item}
              onClick={() => change(item)}
              className={SEGMENT}
            >
              {locale === item && (
                <Check className="size-3.5" aria-hidden="true" />
              )}
              {LOCALE_NAMES[item]}
            </button>
          ))}
        </div>
      </fieldset>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-xs font-medium text-white/60">
          {t.prefs.theme}
        </legend>
        <div className="flex gap-1 rounded-lg bg-white/8 p-1">
          {THEMES.map((item) => (
            <button
              key={item.value}
              type="button"
              aria-pressed={theme === item.value}
              onClick={() => setTheme(item.value)}
              className={cn(SEGMENT)}
            >
              <item.icon className="size-4" aria-hidden="true" />
              {t.prefs[item.value]}
            </button>
          ))}
        </div>
      </fieldset>
    </div>
  )
}
