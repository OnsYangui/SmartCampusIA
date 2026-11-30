"use client"

import Image from "next/image"
import Link from "next/link"

import { useI18n } from "@/components/i18n-provider"

/** Official NAU Sfax logo with the name of this space, for navy surfaces. */
export function Brand() {
  const { t } = useI18n()
  return (
    <Link
      href="/"
      aria-label={t.brand.home}
      className="flex shrink-0 items-center gap-3 rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ochre"
    >
      <Image
        src="/brand/nau-white.png"
        alt="North American Private University, Sfax"
        width={600}
        height={145}
        priority
        className="h-8 w-auto sm:h-9"
      />
      <span
        aria-hidden="true"
        className="hidden h-7 w-px bg-white/25 xl:block"
      />
      <span className="hidden text-sm leading-tight font-medium text-white/80 xl:block">
        {t.brand.tagline}
      </span>
    </Link>
  )
}
