import type { Metadata } from "next"
import {
  IBM_Plex_Sans,
  IBM_Plex_Sans_Arabic,
  IBM_Plex_Sans_Condensed,
} from "next/font/google"

import "./globals.css"
import { AuthProvider } from "@/components/auth-provider"
import { ChatProvider } from "@/components/chat/chat-provider"
import { ChatWidget } from "@/components/chat/chat-widget"
import { I18nProvider } from "@/components/i18n-provider"
import { MotionRoot } from "@/components/motion"
import { ThemeProvider } from "@/components/theme-provider"
import { direction } from "@/lib/i18n"
import { getI18n } from "@/lib/i18n/server"
import { cn } from "@/lib/utils"

const plexSans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-sans",
})

const plexCondensed = IBM_Plex_Sans_Condensed({
  subsets: ["latin"],
  weight: ["500", "600", "700"],
  variable: "--font-display",
})

const plexArabic = IBM_Plex_Sans_Arabic({
  subsets: ["arabic"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-arabic",
  preload: false,
})

export const metadata: Metadata = {
  metadataBase: new URL(
    process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000"
  ),
  title: {
    default: "Espace orientation | Groupe NAU",
    template: "%s | Groupe NAU",
  },
  description:
    "Espace officiel d’orientation du Groupe NAU à Sfax : formations, admission et accompagnement des futurs étudiants.",
  applicationName: "Espace orientation | Groupe NAU",
  openGraph: {
    type: "website",
    locale: "fr_TN",
    siteName: "Groupe NAU",
    title: "Espace orientation | Groupe NAU",
    description:
      "Formations, admission et orientation pour les futurs étudiants du Groupe NAU à Sfax.",
    images: [
      {
        url: "/brand/campus-nau.webp",
        width: 1200,
        height: 630,
        alt: "Campus du Groupe NAU à Sfax",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "Espace orientation | Groupe NAU",
    description:
      "Formations, admission et orientation pour les futurs étudiants du Groupe NAU à Sfax.",
    images: ["/brand/campus-nau.webp"],
  },
  icons: {
    icon: [
      { url: "/icon.svg", type: "image/svg+xml", sizes: "16x16" },
      { url: "/icon.svg", type: "image/svg+xml", sizes: "32x32" },
    ],
    apple: [{ url: "/apple-icon", sizes: "180x180", type: "image/png" }],
  },
}

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  const { locale } = await getI18n()
  return (
    <html
      lang={locale}
      dir={direction(locale)}
      suppressHydrationWarning
      className={cn(
        "antialiased",
        plexSans.variable,
        plexCondensed.variable,
        plexArabic.variable
      )}
    >
      {/* Browser extensions (Grammarly, ColorZilla…) add attributes to <body> before hydration */}
      <body suppressHydrationWarning>
        <ThemeProvider>
          <I18nProvider locale={locale}>
            <AuthProvider>
              <MotionRoot>
                <ChatProvider>
                  {children}
                  <ChatWidget />
                </ChatProvider>
              </MotionRoot>
            </AuthProvider>
          </I18nProvider>
        </ThemeProvider>
      </body>
    </html>
  )
}
