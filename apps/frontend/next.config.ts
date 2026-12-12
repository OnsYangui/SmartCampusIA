import type { NextConfig } from "next"
import { fileURLToPath } from "node:url"

// Server-side only: where the Next.js server forwards /api/v1/* (same origin for the browser,
// required for HttpOnly cookies).
const API_INTERNAL_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000"
const PROJECT_ROOT = fileURLToPath(new URL(".", import.meta.url))

// Framing, MIME sniffing and referrer protections, on pages and on proxied API responses. The
// policy leaves scripts alone: Next's inline scripts would need a nonce on every request.
const SECURITY_HEADERS = [
  {
    key: "Content-Security-Policy",
    // No object-src: it can stop the built-in viewer from opening a cited PDF.
    value: "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
  },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), geolocation=()" },
]

const nextConfig: NextConfig = {
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: SECURITY_HEADERS }]
  },
  turbopack: { root: PROJECT_ROOT },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${API_INTERNAL_URL}/api/v1/:path*`,
      },
    ]
  },

  experimental: {
    proxyTimeout: 180_000,
  },
}

export default nextConfig
