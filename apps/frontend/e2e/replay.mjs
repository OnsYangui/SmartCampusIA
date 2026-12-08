// Types a conversation file into the running application and records what a visitor reads.
// node e2e/replay.mjs <conversations.json> <out.json> <screenshot-prefix>
import { readFileSync, writeFileSync } from "node:fs"
import { openBrowser, sleep } from "./browser.mjs"

const [source, target, prefix] = process.argv.slice(2)
const { conversations } = JSON.parse(readFileSync(source, "utf-8"))
const STORED = `JSON.parse(sessionStorage.getItem("smartcampus.messages")||"[]")`
const ANSWERS = `${STORED}.filter((m)=>m.role==="assistant")`

const browser = await openBrowser("http://127.0.0.1:3000")
const out = []
try {
  for (const [number, turns] of conversations.entries()) {
    await browser.clearCookies()
    await browser.goto("/chat")
    await browser.js("sessionStorage.clear()")
    await browser.goto("/chat")
    await browser.resize(1280, 900)
    for (const { q } of turns) {
      await browser.until("!!document.querySelector('#chat-message')")
      const before = await browser.js(`${ANSWERS}.length`)
      await browser.fill("#chat-message", q)
      await sleep(200)
      await browser.js("document.querySelector('#chat-message').form.requestSubmit()")
      await browser.until(`${ANSWERS}.length > ${before}`, 120)
      await sleep(600)
      const reply = await browser.js(`${ANSWERS}.at(-1)`)
      out.push({ c: number, q, reply })
      writeFileSync(target, JSON.stringify(out, null, 1))
      await sleep(7000) // record answers are instant: stay under the rate limit
    }
    await browser.shot(`${prefix}-${number}.png`)
  }
} finally {
  await browser.close()
}
console.log(`${out.length} réponses`)
