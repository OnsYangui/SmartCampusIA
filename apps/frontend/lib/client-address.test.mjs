import assert from "node:assert/strict"
import { test } from "node:test"

import { sanitizeForwarding } from "./client-address.mjs"

const run = (remote, headers, trusted = []) => {
  const request = { socket: { remoteAddress: remote }, headers: { ...headers } }
  sanitizeForwarding(request, trusted)
  return request.headers
}

test("a client cannot choose the address it is counted by", () => {
  const headers = run("198.51.100.7", {
    "x-forwarded-for": "203.0.113.1",
    "x-real-ip": "203.0.113.2",
    forwarded: "for=203.0.113.3",
  })
  assert.deepEqual(headers, { "x-forwarded-for": "198.51.100.7" })
})

test("an IPv4 address mapped in IPv6 is written plainly", () => {
  assert.equal(run("::ffff:127.0.0.1", {})["x-forwarded-for"], "127.0.0.1")
})

test("a trusted proxy gives the visitor, ignoring what the visitor prepended", () => {
  const headers = run(
    "10.0.0.2",
    { "x-forwarded-for": "203.0.113.9, 198.51.100.7, 10.0.0.3" },
    ["10.0.0.2", "10.0.0.3"]
  )
  assert.equal(headers["x-forwarded-for"], "198.51.100.7")
})
