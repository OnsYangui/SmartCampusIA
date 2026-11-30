"use client"

import { CircleAlert, Eye, EyeOff, Loader2, Lock, Mail } from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import { useRouter, useSearchParams } from "next/navigation"
import { useEffect, useRef, useState } from "react"

import { useAuth } from "@/components/auth-provider"
import { useI18n } from "@/components/i18n-provider"
import { Button } from "@/components/ui/button"
import { ApiError, HOME_BY_ROLE, safeNext } from "@/lib/auth"
import { cn } from "@/lib/utils"

const FIELD =
  "peer h-12 w-full rounded-xl border border-input bg-background ps-11 pe-3 text-[15px] outline-none transition-[border-color,box-shadow,background-color] duration-200 placeholder:text-muted-foreground/70 hover:border-foreground/25 focus-visible:border-ring focus-visible:bg-card focus-visible:ring-4 focus-visible:ring-ring/15 read-only:opacity-70 aria-invalid:border-destructive aria-invalid:focus-visible:ring-destructive/15"
const ICON =
  "pointer-events-none absolute start-3.5 top-1/2 size-[18px] -translate-y-1/2 text-muted-foreground transition-colors duration-200 peer-focus-visible:text-primary peer-aria-invalid:text-destructive"
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function FieldError({ id, message }: { id: string; message: string | null }) {
  return (
    <AnimatePresence initial={false}>
      {message && (
        <motion.p
          id={id}
          initial={{ opacity: 0, height: 0, y: -4 }}
          animate={{ opacity: 1, height: "auto", y: 0 }}
          exit={{ opacity: 0, height: 0, y: -4 }}
          transition={{ duration: 0.2 }}
          className="flex items-center gap-1.5 overflow-hidden text-sm text-destructive"
        >
          <CircleAlert className="size-4 shrink-0" aria-hidden="true" />
          {message}
        </motion.p>
      )}
    </AnimatePresence>
  )
}

export function LoginForm() {
  const { user, loading, signIn } = useAuth()
  const router = useRouter()
  const { t: all } = useI18n()
  const t = all.login
  const next = safeNext(useSearchParams().get("next"))
  const emailRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)

  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const [touched, setTouched] = useState({ email: false, password: false })
  const [error, setError] = useState<{ message: string; at: number } | null>(
    null
  )
  const [pending, setPending] = useState(false)

  const emailValid = EMAIL.test(email.trim())
  const emailError = touched.email && !emailValid ? t.emailInvalid : null
  const passwordError = touched.password && !password ? t.passwordMissing : null

  useEffect(() => {
    if (!loading && user) router.replace(next ?? HOME_BY_ROLE[user.role])
  }, [loading, user, next, router])

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    setTouched({ email: true, password: true })
    if (!emailValid || !password) {
      // Send keyboard and screen-reader users straight to the first field to fix.
      ;(emailValid ? passwordRef : emailRef).current?.focus()
      return
    }
    setError(null)
    setPending(true)
    try {
      const signedIn = await signIn(email.trim(), password)
      router.replace(next ?? HOME_BY_ROLE[signedIn.role])
    } catch (caught) {
      const status = caught instanceof ApiError ? caught.status : 0
      const message =
        status === 401
          ? t.invalid
          : status === 0 || status >= 500
            ? t.serverError
            : t.failed
      setError({ message, at: Date.now() })
      setPending(false)
      passwordRef.current?.select()
    }
  }

  const describe = (fieldError: string | null, id: string) =>
    fieldError ? id : error ? "login-error" : undefined

  return (
    <form
      onSubmit={onSubmit}
      className="flex flex-col gap-5"
      noValidate
      aria-busy={pending}
    >
      <div className="flex flex-col gap-2">
        <label htmlFor="email" className="text-sm font-medium">
          {t.email}
        </label>
        <div className="relative">
          <input
            ref={emailRef}
            id="email"
            name="email"
            type="email"
            dir="ltr"
            inputMode="email"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            required
            readOnly={pending}
            placeholder={t.emailPlaceholder}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            // Flag a malformed address once typed, not an empty field the visitor merely tabbed past.
            onBlur={() =>
              email && setTouched((current) => ({ ...current, email: true }))
            }
            aria-invalid={emailError || error ? true : undefined}
            aria-describedby={describe(emailError, "email-error")}
            className={cn(FIELD, "pe-11 rtl:text-end")}
          />
          <Mail className={ICON} aria-hidden="true" />
        </div>
        <FieldError id="email-error" message={emailError} />
      </div>

      <div className="flex flex-col gap-2">
        <label htmlFor="password" className="text-sm font-medium">
          {t.password}
        </label>
        <div className="relative">
          <input
            ref={passwordRef}
            id="password"
            name="password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            required
            readOnly={pending}
            placeholder={t.passwordPlaceholder}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-invalid={passwordError || error ? true : undefined}
            aria-describedby={describe(passwordError, "password-error")}
            className={cn(FIELD, "pe-12")}
          />
          <Lock className={ICON} aria-hidden="true" />
          <button
            type="button"
            onClick={() => setShowPassword((value) => !value)}
            aria-label={showPassword ? t.hide : t.show}
            aria-pressed={showPassword}
            aria-controls="password"
            className="absolute end-2 top-1/2 grid size-9 -translate-y-1/2 place-items-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40 focus-visible:outline-none"
          >
            <AnimatePresence mode="wait" initial={false}>
              <motion.span
                key={showPassword ? "hide" : "show"}
                initial={{ opacity: 0, scale: 0.7 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.7 }}
                transition={{ duration: 0.15 }}
              >
                {showPassword ? (
                  <EyeOff className="size-[18px]" />
                ) : (
                  <Eye className="size-[18px]" />
                )}
              </motion.span>
            </AnimatePresence>
          </button>
        </div>
        <FieldError id="password-error" message={passwordError} />
      </div>

      <AnimatePresence mode="wait">
        {error && (
          <motion.p
            key={error.at}
            id="login-error"
            role="alert"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0, x: [0, -6, 6, -3, 3, 0] }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.4 }}
            className="flex items-start gap-2.5 rounded-xl border border-destructive/40 bg-destructive/8 px-3.5 py-3 text-sm"
          >
            <CircleAlert
              className="mt-0.5 size-4 shrink-0 text-destructive"
              aria-hidden="true"
            />
            {error.message}
          </motion.p>
        )}
      </AnimatePresence>

      <Button
        type="submit"
        variant="gold"
        size="xl"
        disabled={pending}
        className="mt-1 h-12 transition-[transform,box-shadow,background-color] duration-200 hover:-translate-y-0.5 hover:shadow-[0_14px_28px_-12px_rgb(196_146_39/80%)] active:translate-y-0 disabled:opacity-80 motion-reduce:hover:translate-y-0"
      >
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={pending ? "pending" : "idle"}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.15 }}
            className="inline-flex items-center gap-2"
          >
            {pending && (
              <Loader2
                className="size-4 animate-spin motion-reduce:animate-none"
                aria-hidden="true"
              />
            )}
            {pending ? t.pending : t.submit}
          </motion.span>
        </AnimatePresence>
      </Button>
    </form>
  )
}
