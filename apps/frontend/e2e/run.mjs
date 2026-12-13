// Browser and integration tests of the assistant: real Next server, real API, real PostgreSQL
// (*_test database), real Chrome, and a fake language model — no GPU, nothing downloaded.
//
//   npm run build && npm run test:e2e        (PostgreSQL up, ports 3000, 8000 free)
//   E2E_SHOTS=<folder> npm run test:e2e      also writes screenshots
import assert from "node:assert/strict"
import { spawn, spawnSync } from "node:child_process"
import { randomBytes } from "node:crypto"
import { createServer } from "node:http"
import { createConnection } from "node:net"
import { join, resolve } from "node:path"
import { fileURLToPath } from "node:url"

import { openBrowser, sleep } from "./browser.mjs"

const FRONTEND = fileURLToPath(new URL("..", import.meta.url))
const BACKEND = resolve(FRONTEND, "../backend")
const PYTHON = join(
  BACKEND,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python"
)
const BASE = "http://127.0.0.1:3000"
const MODEL_PORT = 11999
const PASSWORD = `${randomBytes(12).toString("hex")}-Aa1`
const SHOTS = process.env.E2E_SHOTS && resolve(process.env.E2E_SHOTS)

// --- fake Ollama --------------------------------------------------------------------------------
const VALID = "La licence dure 3 ans [1]."
let aborted = 0

function answerTo(question) {
  if (question.includes("frais"))
    return `${VALID} Les frais sont de 9900 DT [1].`
  if (question.includes("lentement"))
    return `${VALID} ${"Encore un mot. ".repeat(40)}`
  return `${VALID} Elle se prépare ensuite.`
}

const model = createServer((request, response) => {
  let raw = ""
  request.on("data", (piece) => (raw += piece))
  request.on("end", async () => {
    const body = raw ? JSON.parse(raw) : {}
    if (request.url === "/api/embed") {
      const vector = [1, ...Array(1023).fill(0)]
      response.end(JSON.stringify({ embeddings: body.input.map(() => vector) }))
      return
    }
    const turn = body.messages.at(-1).content
    const content = JSON.stringify({
      answer: answerTo(turn),
      citations: [1],
      grounded: true,
    })
    if (!body.stream) {
      await sleep(400)
      response.end(JSON.stringify({ message: { content } }))
      return
    }
    response.on("close", () => !response.writableFinished && aborted++)
    for (let i = 0; i < content.length && !response.destroyed; i += 4) {
      response.write(
        `${JSON.stringify({ message: { content: content.slice(i, i + 4) } })}\n`
      )
      await sleep(60)
    }
    response.end()
  })
})

// --- servers ------------------------------------------------------------------------------------
const busy = (port) =>
  new Promise((done) => {
    const socket = createConnection({ port, host: "127.0.0.1" })
    socket.on("connect", () => (socket.destroy(), done(true)))
    socket.on("error", () => done(false))
  })

for (const port of [3000, 8000, MODEL_PORT])
  assert.ok(!(await busy(port)), `le port ${port} est déjà utilisé`)

await new Promise((done) => model.listen(MODEL_PORT, "127.0.0.1", done))
const env = {
  ...process.env,
  E2E_PASSWORD: PASSWORD,
  OLLAMA_BASE_URL: `http://127.0.0.1:${MODEL_PORT}`,
  INDEXING_INTERVAL_SECONDS: "0",
  API_INTERNAL_URL: "http://127.0.0.1:8000",
  HOST: "127.0.0.1",
  PYTHONIOENCODING: "utf-8",
}
const backend = spawn(PYTHON, ["-m", "scripts.e2e_server", "serve"], {
  cwd: BACKEND,
  env,
  stdio: "inherit",
})
const frontend = spawn(process.execPath, ["server.mjs"], {
  cwd: FRONTEND,
  env,
  stdio: ["ignore", "ignore", "inherit"],
})

const stop = (child) =>
  process.platform === "win32"
    ? spawnSync("taskkill", ["/F", "/T", "/PID", String(child.pid)])
    : child.kill()

// --- scenarios ----------------------------------------------------------------------------------
const results = []
async function scenario(name, run) {
  try {
    const note = await run()
    results.push(true)
    console.log(`ok   ${name}${note ? ` (${note})` : ""}`)
  } catch (error) {
    results.push(false)
    console.log(`FAIL ${name}\n     ${error.message}`)
  }
}

let browser
const shot = async (name) => SHOTS && browser.shot(join(SHOTS, `${name}.png`))
const shot4 = async (name) =>
  process.env.E2E_SHOTS4 &&
  browser.shot(join(resolve(process.env.E2E_SHOTS4), `${name}.png`))
const LIVE = `document.querySelector('[data-testid="live-answer"]')`
// Model text shown before the checked answer: there must never be any.
const watch = () =>
  browser.js(
    `window.__early=false;new MutationObserver(()=>{if(${LIVE})window.__early=true}).observe(document.body,{childList:true,subtree:true})`
  )
const early = () => browser.js("window.__early")
const STORED = `JSON.parse(sessionStorage.getItem("smartcampus.messages")||"[]")`
const replies = `${STORED}.filter((m)=>m.role==="assistant")`
const noOverflow = () =>
  browser.js("document.documentElement.scrollWidth <= window.innerWidth")

async function newChat(locale = "fr") {
  await browser.goto("/chat", locale)
  await browser.js("sessionStorage.clear()")
  await browser.goto("/chat", locale)
}

async function ask(question) {
  await browser.until("!!document.querySelector('#chat-message')")
  await browser.fill("#chat-message", question)
  await sleep(150)
  await browser.js(
    "document.querySelector('#chat-message').form.requestSubmit()"
  )
}

async function signIn(email) {
  await browser.until("!!document.querySelector('input[type=email]')")
  await browser.fill("input[type=email]", email)
  await browser.fill("input[type=password]", PASSWORD)
  await sleep(150)
  await browser.js(
    "document.querySelector('input[type=password]').form.requestSubmit()"
  )
}

try {
  for (let i = 0; ; i++) {
    try {
      if (
        (await fetch("http://127.0.0.1:8000/api/v1/health")).ok &&
        (await fetch(`${BASE}/api/v1/health`)).ok
      )
        break
    } catch {
      // not listening yet
    }
    assert.ok(i < 60, "les serveurs n'ont pas démarré")
    await sleep(1000)
  }
  browser = await openBrowser(BASE)

  await scenario(
    "progress shows first, then only the checked and cited answer",
    async () => {
      await newChat()
      await watch()
      const started = Date.now()
      await ask("Combien de temps dure la licence ?")
      await browser.until(
        `!!document.querySelector('[role="status"]') || !!${LIVE}`,
        5
      )
      const progress = Date.now() - started
      assert.ok(progress < 1000, `indicateur après ${progress} ms`)
      await shot("01-reponse-en-cours")
      await browser.until(`${replies}.length === 1`)
      assert.equal(await early(), false, "texte affiché avant vérification")
      const reply = await browser.js(`${replies}[0]`)
      assert.equal(reply.status, "answered")
      assert.equal(
        reply.sources[0].href,
        "https://iit.tn/licence-informatique/"
      )
      await sleep(600)
      await shot("02-reponse-citee")
      return `indicateur à ${progress} ms (modèle factice)`
    }
  )

  await scenario(
    "an answer refused at the end leaves nothing on screen",
    async () => {
      await newChat()
      await watch()
      await ask("Quels sont les frais en informatique selon le guide ?")
      await browser.until(`${replies}.length === 1`)
      await sleep(600)
      assert.equal(await browser.js(`${replies}[0].status`), "no_evidence")
      const page = await browser.js("document.body.innerText")
      assert.doesNotMatch(page, /9900|3 ans/)
      assert.equal(await early(), false, "texte affiché avant vérification")
      await shot("03-reponse-retiree")
    }
  )

  await scenario("the stop button ends the generation", async () => {
    await newChat()
    const before = aborted
    await ask("Répondez lentement")
    await browser.until(
      `!!document.querySelector('[aria-label="Arrêter la réponse"]')`
    )
    await sleep(1500) // the model is writing, nothing of it is shown
    await shot("04-bouton-arreter")
    await browser.js(
      `document.querySelector('[aria-label="Arrêter la réponse"]').click()`
    )
    await browser.until(
      `!${LIVE} && !document.querySelector('[aria-label="Arrêter la réponse"]')`
    )
    for (let i = 0; i < 60 && aborted === before; i++) await sleep(100)
    assert.equal(aborted, before + 1, "le modèle n'a pas été interrompu")
    assert.equal(await browser.js(`${replies}.length`), 0)
    assert.equal(
      await browser.js(`!!document.querySelector('[role="alert"] button')`),
      false
    )
  })

  await scenario(
    "Arabic: translated controls, no horizontal scroll",
    async () => {
      await newChat("ar")
      await ask("Répondez lentement")
      await browser.until(
        `!!document.querySelector('[aria-label="إيقاف الرد"]')`
      )
      assert.ok(
        await browser.js(
          `!!document.querySelector('[aria-label="إيقاف الرد"]')`
        )
      )
      assert.ok(await noOverflow())
      await shot("05-arabe-en-cours")
      await browser.js(
        `document.querySelector('[aria-label="إيقاف الرد"]').click()`
      )
    }
  )

  await scenario(
    "five visitors at once are all answered and /health stays quick",
    async () => {
      const visit = async () => {
        const created = await fetch(`${BASE}/api/v1/sessions`, {
          method: "POST",
        })
        const cookie = created.headers
          .getSetCookie()
          .map((c) => c.split(";")[0])
        const { id } = await created.json()
        const response = await fetch(`${BASE}/api/v1/sessions/${id}/messages`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Cookie: cookie.join("; "),
          },
          body: JSON.stringify({
            message: "Combien de temps dure la licence ?",
          }),
        })
        return { status: response.status, body: await response.text() }
      }
      const all = Promise.all(Array.from({ length: 5 }, visit))
      await sleep(500)
      const started = Date.now()
      assert.ok((await fetch(`${BASE}/api/v1/health`)).ok)
      const health = Date.now() - started
      const answers = await all
      assert.ok(
        answers.every(
          (a) => a.status === 200 && a.body.includes("event: final")
        )
      )
      assert.ok(
        answers.some((a) => a.body.includes('"queued"')),
        "aucune mise en file"
      )
      assert.ok(health < 200, `/health en ${health} ms`)
      return `/health en ${health} ms pendant la file`
    }
  )

  await scenario("the analytics page asks visitors to sign in", async () => {
    await browser.goto("/dashboard/assistant")
    await browser.until("location.pathname === '/login'")
  })

  await scenario("staff see counters and documents to check", async () => {
    await signIn("e2e-admin@example.tn")
    await browser.until("location.pathname === '/dashboard/assistant'")
    await browser.until(
      `!!document.querySelector('[data-testid="assistant-stats"]')`
    )
    await sleep(800)
    const text = await browser.js("document.querySelector('main').innerText")
    assert.match(text, /Réponses avec sources/)
    assert.match(text, /Chiffre ou lien absent des sources/)
    assert.match(text, /Texte de remplissage/)
    await shot("06-suivi-assistant")
    await browser.resize(390, 844)
    assert.ok(await noOverflow(), "défilement horizontal sur mobile")
    await shot("07-suivi-assistant-mobile")
  })

  await scenario(
    "pages and API answers carry the security headers",
    async () => {
      for (const path of ["/", "/api/v1/health"]) {
        const { headers } = await fetch(BASE + path)
        assert.equal(headers.get("x-frame-options"), "DENY", path)
        assert.equal(headers.get("x-content-type-options"), "nosniff", path)
        assert.match(
          headers.get("content-security-policy"),
          /frame-ancestors 'none'/
        )
      }
    }
  )

  await scenario(
    "a document given a past validity date is marked expired",
    async () => {
      await browser.resize(1280, 900)
      await browser.goto("/documents")
      const button = (label) =>
        `[...document.querySelectorAll("button")].find((b)=>b.textContent.trim()===${JSON.stringify(label)})`
      await browser.until(`!!${button("⋯")}`)
      await browser.js(`${button("⋯")}.click()`)
      await browser.until(`!!${button("Modifier")}`)
      await browser.js(`${button("Modifier")}.click()`)
      await browser.until("!!document.querySelector('input[type=date]')")
      await browser.fill("input[type=date]", "2020-01-01")
      await sleep(150)
      await shot4("01-validite-document")
      await browser.js(
        "document.querySelector('input[type=date]').form.requestSubmit()"
      )
      await browser.until(`document.body.innerText.includes("Expiré")`)
      await shot4("02-document-expire")
      // A web page is updated by the import, never by uploading a file.
      assert.doesNotMatch(
        await browser.js("document.body.innerText"),
        /Nouvelle\s+version/
      )
      await browser.goto("/dashboard/assistant")
      await browser.until(
        `document.body.innerText.includes("plus utilisé par l'assistant")`
      )
      await shot4("03-rappel-expiration")
    }
  )

  await scenario(
    "a document is published only after approval, then can be rejected",
    async () => {
      await browser.goto("/documents")
      const button = (label) =>
        `[...document.querySelectorAll("button")].find((b)=>b.textContent.trim()===${JSON.stringify(label)})`
      const state = () =>
        browser.js(
          `document.querySelector('[data-testid="review-state"]')?.textContent`
        )
      // The first row expired in the scenario above: the second one is used.
      await browser.until(
        `!!document.querySelector('[data-testid="review-state"]')`
      )
      const second = `document.querySelectorAll("button[aria-label^=Plus]")[1]`
      const act = async (label, expected) => {
        await browser.js(`${second}.click()`)
        await browser.until(`!!${button(label)}`)
        await browser.js(`${button(label)}.click()`)
        await browser.until(
          `document.querySelector('[data-testid="review-state"]')?.textContent===${JSON.stringify(expected)}`
        )
      }
      await act("Rejeter", "Rejeté")
      await act("Approuver", "Approuvé, non publié")
      await act("Publier", "Publié")
      assert.equal(await state(), "Publié")
      await browser.goto("/dashboard/assistant")
      await browser.until(
        `!!document.querySelector('[data-testid="assistant-stats"]')`
      )
    }
  )

  await scenario(
    "a manager's counters cover their institution only",
    async () => {
      const total = () =>
        browser.js(
          `Number(document.querySelector('[data-testid="assistant-stats"] dd').textContent)`
        )
      const all = await total()
      await browser.clearCookies()
      await browser.goto("/login?next=/dashboard/assistant")
      await signIn("e2e-manager@example.tn")
      await browser.until(
        `!!document.querySelector('[data-testid="assistant-stats"]')`
      )
      await sleep(500)
      const own = await total()
      // The refusal that names no institution is counted for the administrator only.
      assert.ok(
        own > 0 && own < all,
        `responsable ${own}, administrateur ${all}`
      )
      assert.match(
        await browser.js("document.body.innerText"),
        /votre établissement/
      )
      await shot4("04-suivi-responsable")
    }
  )

  await scenario("no JavaScript error", async () =>
    assert.deepEqual(browser.errors, [])
  )
} finally {
  await browser?.close()
  stop(frontend)
  stop(backend)
  model.closeAllConnections()
  model.close()
  spawnSync(PYTHON, ["-m", "scripts.e2e_server", "clean"], {
    cwd: BACKEND,
    stdio: "inherit",
  })
}
const failed = results.filter((passed) => !passed).length
console.log(`${results.length - failed}/${results.length} scénarios réussis`)
process.exitCode = failed || !results.length ? 1 : 0
