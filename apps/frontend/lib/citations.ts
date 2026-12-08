export type Segment = { text: string } | { citation: number }

/** Splits an answer on its "[n]" references; only numbers that have a source become citations. */
export function splitCitations(text: string, numbers: number[]): Segment[] {
  const segments: Segment[] = []
  let plain = 0
  for (const match of text.matchAll(/\[(\d{1,2})\]/g)) {
    const citation = Number(match[1])
    if (!numbers.includes(citation)) continue
    if (match.index > plain)
      segments.push({ text: text.slice(plain, match.index) })
    segments.push({ citation })
    plain = match.index + match[0].length
  }
  if (plain < text.length) segments.push({ text: text.slice(plain) })
  return segments
}
