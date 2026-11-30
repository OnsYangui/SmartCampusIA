"use client"

import {
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
} from "motion/react"
import Image from "next/image"
import { useEffect } from "react"

const EASE = [0.16, 1, 0.3, 1] as const

/**
 * The campus photo behind the login card: a slow zoom-out on arrival, a navy veil that lifts, and
 * a few pixels of pointer parallax on mouse/trackpad devices. Only transform and opacity animate.
 */
export function LoginBackdrop() {
  const reduced = useReducedMotion()
  const pointerX = useMotionValue(0)
  const pointerY = useMotionValue(0)
  const x = useSpring(pointerX, { stiffness: 40, damping: 20 })
  const y = useSpring(pointerY, { stiffness: 40, damping: 20 })

  useEffect(() => {
    if (reduced || !window.matchMedia("(pointer: fine)").matches) return
    function onMove(event: PointerEvent) {
      pointerX.set((event.clientX / window.innerWidth - 0.5) * -16)
      pointerY.set((event.clientY / window.innerHeight - 0.5) * -10)
    }
    window.addEventListener("pointermove", onMove, { passive: true })
    return () => window.removeEventListener("pointermove", onMove)
  }, [reduced, pointerX, pointerY])

  return (
    <div aria-hidden="true" className="absolute inset-0 -z-10 overflow-hidden">
      <motion.div
        style={{ x, y }}
        className="absolute -inset-4 will-change-transform"
      >
        <motion.div
          initial={{ scale: 1.14 }}
          animate={{ scale: 1.02 }}
          transition={{ duration: 16, ease: EASE }}
          className="relative size-full will-change-transform"
        >
          <Image
            src="/brand/campus-nau.webp"
            alt=""
            fill
            priority
            sizes="100vw"
            className="object-cover"
          />
        </motion.div>
      </motion.div>
      <div className="absolute inset-0 bg-[linear-gradient(115deg,rgb(10_35_66/92%)_0%,rgb(10_35_66/78%)_45%,rgb(10_35_66/62%)_100%)]" />
      <motion.div
        initial={{ opacity: 1 }}
        animate={{ opacity: 0 }}
        transition={{ duration: 1.4, ease: "easeOut" }}
        className="absolute inset-0 bg-deep"
      />
    </div>
  )
}

const card = {
  hidden: { opacity: 0, y: 28, scale: 0.98 },
  shown: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: {
      duration: 0.7,
      ease: EASE,
      delay: 0.25,
      staggerChildren: 0.07,
      delayChildren: 0.45,
    },
  },
}
const part = {
  hidden: { opacity: 0, y: 10 },
  shown: { opacity: 1, y: 0, transition: { duration: 0.45, ease: EASE } },
}

export function LoginCard({
  children,
  className,
}: {
  children: React.ReactNode
  className?: string
}) {
  return (
    <motion.div
      variants={card}
      initial="hidden"
      animate="shown"
      className={className}
    >
      {children}
    </motion.div>
  )
}

/** A block of the card that enters just after it, one after another. */
export function LoginCardPart({
  children,
  className,
}: {
  children: React.ReactNode
  className?: string
}) {
  return (
    <motion.div variants={part} className={className}>
      {children}
    </motion.div>
  )
}
