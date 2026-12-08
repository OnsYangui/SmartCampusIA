// Next.js behind a server of our own, only to fix the client address (lib/client-address.mjs).
import { createServer } from "node:http"
import next from "next"

import { sanitizeForwarding } from "./lib/client-address.mjs"

const dev = process.argv.includes("--dev")
process.env.NODE_ENV ??= dev ? "development" : "production"
const port = Number(process.env.PORT ?? 3000)

const app = next({ dev, port })
await app.prepare()
const handle = app.getRequestHandler()
const upgrade = app.getUpgradeHandler()
const trusted = (process.env.TRUSTED_PROXIES ?? "")
  .split(",")
  .map((address) => address.trim())
  .filter(Boolean)

createServer((request, response) => {
  sanitizeForwarding(request, trusted)
  handle(request, response)
})
  .on("upgrade", (request, socket, head) => {
    sanitizeForwarding(request, trusted)
    upgrade(request, socket, head)
  })
  .listen(port, process.env.HOST, () => {
    console.log(
      `> http://localhost:${port} (${dev ? "développement" : "production"})`
    )
  })
