const plain = (address) => (address ?? "").trim().replace(/^::ffff:/i, "")

/**
 * Rewrites the forwarding headers before Next.js sees them: the backend counts requests by
 * address, and Next.js would otherwise pass on whatever the client wrote. The header is read
 * only when the connection comes from a trusted proxy, from its right end (added by proxies).
 */
export function sanitizeForwarding(request, trusted = []) {
  const remote = plain(request.socket.remoteAddress)
  let client = remote
  if (trusted.includes(remote)) {
    const hops = String(request.headers["x-forwarded-for"] ?? "")
      .split(",")
      .map(plain)
      .filter(Boolean)
    client = hops.reverse().find((hop) => !trusted.includes(hop)) ?? remote
  }
  delete request.headers["x-real-ip"]
  delete request.headers.forwarded
  request.headers["x-forwarded-for"] = client
}
