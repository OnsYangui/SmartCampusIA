import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

// Transpiled here so the test also runs on the Node 20 of the CI.
const source = readFileSync(new URL("./citations.ts", import.meta.url), "utf8")
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
})
const { splitCitations } = await import(
  `data:text/javascript,${encodeURIComponent(outputText)}`
)

test("each known reference becomes its own citation segment", () => {
  assert.deepEqual(splitCitations("5800 DT [1][3].", [1, 3]), [
    { text: "5800 DT " },
    { citation: 1 },
    { citation: 3 },
    { text: "." },
  ])
})

test("a reference without a source stays plain text", () => {
  assert.deepEqual(splitCitations("Voir [2] et [1]", [1]), [
    { text: "Voir [2] et " },
    { citation: 1 },
  ])
})

test("text without references is returned as one segment", () => {
  assert.deepEqual(splitCitations("Bonjour", []), [{ text: "Bonjour" }])
})
