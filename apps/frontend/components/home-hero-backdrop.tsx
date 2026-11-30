"use client"

import { motion, useReducedMotion, useScroll, useTransform } from "motion/react"
import Image from "next/image"

/** Decorative, low-amplitude hero movement. It is intentionally absent for reduced motion. */
export function HomeHeroBackdrop({ alt }: { alt: string }) {
  const { scrollY } = useScroll()
  const reduceMotion = useReducedMotion()
  const y = useTransform(scrollY, [0, 720], [0, reduceMotion ? 0 : 54])

  return (
    <motion.div
      className="absolute inset-0 -z-20"
      style={{ y }}
      aria-hidden="true"
    >
      <Image
        src="/brand/campus-nau.webp"
        alt={alt}
        fill
        priority
        sizes="100vw"
        className="scale-105 object-cover object-[70%_center]"
      />
    </motion.div>
  )
}
