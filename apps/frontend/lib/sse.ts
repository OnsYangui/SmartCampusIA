/** Reads a server-sent event stream of `event:` / `data:` JSON blocks (POST, so no EventSource). */
export async function readEvents(
  body: ReadableStream<Uint8Array>,
  onEvent: (name: string, data: Record<string, unknown>) => void
): Promise<void> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    let end = buffer.indexOf("\n\n")
    while (end >= 0) {
      const lines = buffer.slice(0, end).split("\n")
      buffer = buffer.slice(end + 2)
      end = buffer.indexOf("\n\n")
      const name = lines.find((line) => line.startsWith("event: "))
      const data = lines.find((line) => line.startsWith("data: "))
      if (name && data) onEvent(name.slice(7), JSON.parse(data.slice(6)))
    }
  }
}
