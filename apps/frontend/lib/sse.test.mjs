import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const source = readFileSync(new URL("./sse.ts", import.meta.url), "utf8")
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
})
const { readEvents } = await import(
  `data:text/javascript,${encodeURIComponent(outputText)}`
)

const stream = (...pieces) => {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const piece of pieces) controller.enqueue(encoder.encode(piece))
      controller.close()
    },
  })
}

test("events cut anywhere are read whole", async () => {
  const found = []
  await readEvents(
    stream(
      'event: delta\ndata: {"te',
      'xt":"Oui. "}\n\nevent: fi',
      'nal\ndata: {"message":"é"}\n\n'
    ),
    (name, data) => found.push([name, data])
  )
  assert.deepEqual(found, [
    ["delta", { text: "Oui. " }],
    ["final", { message: "é" }],
  ])
})

test("a multi-byte letter split between two packets survives", async () => {
  const bytes = new TextEncoder().encode(
    'event: delta\ndata: {"text":"نعم"}\n\n'
  )
  const cut = bytes.length - 6
  const found = []
  await readEvents(
    new ReadableStream({
      start(controller) {
        controller.enqueue(bytes.slice(0, cut))
        controller.enqueue(bytes.slice(cut))
        controller.close()
      },
    }),
    (name, data) => found.push(data.text)
  )
  assert.deepEqual(found, ["نعم"])
})
