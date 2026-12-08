import assert from "node:assert/strict"
import { readdirSync, readFileSync } from "node:fs"
import { test } from "node:test"

const dir = new URL("../components/chat/", import.meta.url)
// Text written straight into the markup: a literal label, or a line of French prose.
const LITERAL = [
  /(aria-label|title|placeholder|alt)="[^"]*\p{L}{3}[^"]*"/u,
  /<span className="sr-only">\p{Lu}[^<{]+</u,
  /^\s+\p{Lu}\p{Ll}*([ ’'·+]+\p{L}+)+[.…]?$/u,
]

test("the chat takes every visible or spoken text from the translations", () => {
  const found = readdirSync(dir)
    .filter((name) => name.endsWith(".tsx"))
    .flatMap((name) =>
      readFileSync(new URL(name, dir), "utf8")
        .split(/\r?\n/)
        .filter((line) => LITERAL.some((pattern) => pattern.test(line)))
        .map((line) => `${name}: ${line.trim()}`)
    )
  assert.deepEqual(found, [])
})
