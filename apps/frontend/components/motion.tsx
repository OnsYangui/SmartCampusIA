"use client"

import { MotionConfig, motion, type HTMLMotionProps } from "motion/react"

/** Honours the visitor's "reduce motion" setting for every animation below it. */
export function MotionRoot({ children }: { children: React.ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>
}

const rise = {
  hidden: { opacity: 0, y: 18 },
  shown: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.5, ease: [0.22, 1, 0.36, 1] as const },
  },
}

/** Fades its content up the first time it scrolls into view. */
export function Reveal({
  delay = 0,
  ...props
}: HTMLMotionProps<"div"> & { delay?: number }) {
  return (
    <motion.div
      variants={{
        hidden: rise.hidden,
        shown: {
          ...rise.shown,
          transition: { ...rise.shown.transition, delay },
        },
      }}
      initial="hidden"
      whileInView="shown"
      viewport={{ once: true, amount: 0.2 }}
      {...props}
    />
  )
}

/** A list whose <RevealItem> children enter one after another. */
export function RevealList(props: HTMLMotionProps<"ul">) {
  return (
    <motion.ul
      variants={{
        hidden: {},
        shown: { transition: { staggerChildren: 0.08 } },
      }}
      initial="hidden"
      whileInView="shown"
      viewport={{ once: true, amount: 0.15 }}
      {...props}
    />
  )
}

export function RevealItem(props: HTMLMotionProps<"li">) {
  return <motion.li variants={rise} {...props} />
}
