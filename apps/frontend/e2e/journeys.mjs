// Acceptance journeys against the RUNNING application (real model, preview database).
//
//   npm run test:journeys      (app on 127.0.0.1:3000; demo accounts of `python -m app.seed`)
//
// It never writes knowledge: uploads and reviews are tested by e2e/run.mjs on the test database.
// Screenshots go to docs/preuves-final/.
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { fileURLToPath } from "node:url"

import { openBrowser, sleep } from "./browser.mjs"

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:3000"
const SHOTS = fileURLToPath(
  new URL("../../../docs/preuves-final/", import.meta.url)
)
// Read from the backend's .env and typed into the login form only; never printed.
const PASSWORD =
  process.env.DEMO_PASSWORD ??
  readFileSync(new URL("../../backend/.env", import.meta.url), "utf8")
    .match(/^DEMO_PASSWORD=(.*)$/m)?.[1]
    .trim()
    .replace(/^["']|["']$/g, "")
assert.ok(PASSWORD, "DEMO_PASSWORD absent")
const ADMIN = "admin@example.com"
const MANAGER = "resp.academique.iit@example.com"
const INTERVIEWER = "resp.entretien.iit@example.com"

const results = []
async function check(name, run) {
  try {
    const note = await run()
    results.push(true)
    console.log(`ok   ${name}${note ? ` — ${note}` : ""}`)
  } catch (error) {
    results.push(false)
    console.log(`FAIL ${name}\n     ${error.message.slice(0, 300)}`)
  }
}

const browser = await openBrowser(BASE)
const shot = (name) => browser.shot(join(SHOTS, `${name}.png`))
const text = () => browser.js("document.body.innerText")
const STORED = `JSON.parse(sessionStorage.getItem("smartcampus.messages")||"[]")`
const replies = () => browser.js(`${STORED}.filter((m)=>m.role==="assistant")`)
const status = (path, init = "{}") =>
  browser.js(`fetch(${JSON.stringify(path)}, ${init}).then((r)=>r.status)`)
const json = (path) =>
  browser.js(`fetch(${JSON.stringify(path)}).then((r)=>r.json())`)
const noOverflow = () =>
  browser.js("document.documentElement.scrollWidth <= window.innerWidth + 1")

async function ask(question) {
  const before = (await replies()).length
  await browser.until("!!document.querySelector('#chat-message')")
  await browser.fill("#chat-message", question)
  await sleep(200)
  await browser.js(
    "document.querySelector('#chat-message').form.requestSubmit()"
  )
  await browser.until(
    `${STORED}.filter((m)=>m.role==="assistant").length > ${before}`,
    90
  )
  await sleep(500)
  return (await replies()).at(-1)
}

async function signIn(email, password = PASSWORD) {
  await browser.clearCookies()
  await browser.goto("/login")
  await browser.until("!!document.querySelector('input[type=email]')")
  await browser.fill("input[type=email]", email)
  await browser.fill("input[type=password]", password)
  await sleep(200)
  await browser.js(
    "document.querySelector('input[type=password]').form.requestSubmit()"
  )
}

/** Names and labels a screen reader needs; a basic audit, not a full WCAG review. */
const audit = () =>
  browser.js(`(()=>{
    const visible=(e)=>e.getClientRects().length>0
    const named=(e)=>(e.getAttribute("aria-label")||e.getAttribute("title")||e.textContent||"").trim()
      || e.querySelector("img[alt]:not([alt=''])")
    const out=[]
    for (const e of document.querySelectorAll("img:not([alt])")) out.push("image sans alt")
    for (const e of document.querySelectorAll("button,a[href]")) if (visible(e)&&!named(e)) out.push("sans nom: "+e.outerHTML.slice(0,80))
    for (const e of document.querySelectorAll("input:not([type=hidden]),select,textarea"))
      if (visible(e) && !e.labels?.length && !e.getAttribute("aria-label")) out.push("champ sans libellé: "+e.outerHTML.slice(0,80))
    if (!document.querySelector("h1")) out.push("pas de titre h1")
    if (!document.documentElement.lang) out.push("pas de langue")
    return out})()`)

try {
  await check("visitor: cited answer from the official pages", async () => {
    await browser.goto("/chat")
    await browser.js("sessionStorage.clear()")
    await browser.goto("/chat")
    const question = "Quelles formations d'ingénieur propose l'IIT ?"
    let reply = await ask(question)
    // The model is not deterministic: a refusal is retried once, and reported.
    const refusedFirst = reply.status !== "answered"
    if (refusedFirst) reply = await ask(question)
    assert.equal(reply.status, "answered", reply.content)
    assert.ok(reply.sources.length > 0)
    assert.match(reply.sources[0].href, /^https:\/\/(iit|isb)\.tn\//)
    await shot("01-visiteur-reponse-citee")
    return refusedFirst ? "refusée au 1er essai, répondue au 2e" : ""
  })

  await check(
    "visitor: follow-up, and the conversation survives a reload",
    async () => {
      const follow = await ask("Et leurs conditions d'admission ?")
      await browser.goto("/chat")
      assert.ok((await replies()).length >= 2)
      assert.match(await text(), /conditions d'admission \?/)
      return `suivi : ${follow.status}`
    }
  )

  await check("visitor: staff pages and APIs are closed", async () => {
    assert.equal(await status("/api/v1/stats/assistant"), 401)
    assert.equal(await status("/api/v1/documents"), 401)
    await browser.goto("/dashboard")
    await browser.until("location.pathname === '/login'")
  })

  await check(
    "error handling: a failing server shows a message and a retry",
    async () => {
      await browser.goto("/chat")
      await browser.js(`(()=>{const real=window.fetch;window.fetch=(url,init)=>
      String(url).includes("/messages")?Promise.resolve(new Response("",{status:503})):real(url,init)})()`)
      await browser.fill("#chat-message", "Bonjour, une question")
      await sleep(200)
      await browser.js(
        "document.querySelector('#chat-message').form.requestSubmit()"
      )
      await browser.until(`!!document.querySelector('[role="alert"] button')`)
      await shot("02-erreur-et-reessai")
    }
  )

  await check("login: a wrong password is refused with a message", async () => {
    await signIn(INTERVIEWER, "mauvais-mot-de-passe")
    await sleep(2000)
    assert.equal(await browser.js("location.pathname"), "/login")
    assert.ok(await browser.js(`!!document.querySelector('[role="alert"]')`))
    await shot("03-connexion-refusee")
  })

  await check("interview staff: own space only", async () => {
    await signIn(INTERVIEWER)
    await browser.until("location.pathname === '/entretiens'")
    await sleep(800)
    await shot("04-personnel-entretiens")
    assert.equal(await status("/api/v1/stats/assistant"), 403)
    assert.equal(await status("/api/v1/stats/documents"), 403)
    await browser.goto("/dashboard")
    await browser.until(`document.body.innerText.includes("Accès refusé")`)
  })

  let all
  await check(
    "administrator: all documents, analytics, CSRF required",
    async () => {
      await signIn(ADMIN)
      await browser.until("location.pathname !== '/login'")
      await browser.goto("/dashboard")
      await shot("05-admin-tableau-de-bord")
      await browser.goto("/documents")
      await browser.until(`document.body.innerText.includes("Actifs")`)
      await sleep(1000)
      all = await json("/api/v1/documents?status=active&size=100")
      await shot("06-admin-documents")
      // A change without the anti-forgery header is refused.
      assert.equal(
        await status(
          `/api/v1/documents/${(all.items ?? all)[0].id}`,
          `{method:"DELETE"}`
        ),
        403
      )
      await browser.goto("/dashboard/assistant")
      await browser.until(
        `!!document.querySelector('[data-testid="assistant-stats"]')`
      )
      await sleep(800)
      await shot("07-admin-suivi")
    }
  )

  await check("institution manager: own institution only", async () => {
    await signIn(MANAGER)
    await browser.until("location.pathname !== '/login'")
    await browser.goto("/documents")
    await sleep(1500)
    const own = await json("/api/v1/documents?status=active&size=100")
    const list = (v) => v.items ?? v
    assert.ok(list(own).length > 0 && list(own).length <= list(all).length)
    const mine = list(own)[0].institution_id
    assert.ok(list(own).every((d) => d.institution_id === mine))
    const foreign = list(all).find((d) => d.institution_id !== mine)
    if (foreign)
      assert.equal(await status(`/api/v1/documents/${foreign.id}`), 404)
    await shot("09-responsable-documents")
    await browser.goto("/dashboard/assistant")
    await browser.until(
      `!!document.querySelector('[data-testid="assistant-stats"]')`
    )
    await sleep(800)
    const checked = await json("/api/v1/stats/documents")
    const ids = new Set(list(own).map((d) => d.id))
    assert.ok(checked.every((d) => ids.has(d.id) || d.id !== foreign?.id))
    assert.match(await text(), /votre établissement/)
    await shot("10-responsable-suivi")
    return `${list(own).length} documents vus (première page), document d'un autre établissement : 404`
  })

  const PUBLIC = [
    "/",
    "/chat",
    "/formations",
    "/orientation",
    "/login",
    "/confidentialite",
  ]
  await browser.clearCookies()

  await check("mobile 390 px: no horizontal scroll", async () => {
    await browser.resize(390, 844)
    const wide = []
    for (const path of PUBLIC) {
      await browser.goto(path)
      if (!(await noOverflow())) wide.push(path)
      if (path === "/" || path === "/chat")
        await shot(`11-mobile${path === "/" ? "-accueil" : "-chat"}`)
    }
    assert.deepEqual(wide, [])
  })

  await check("Arabic: right-to-left on every public page", async () => {
    await browser.resize(1280, 900)
    const wrong = []
    for (const path of PUBLIC) {
      await browser.goto(path, "ar")
      const dir = await browser.js(
        "document.documentElement.dir + ' ' + document.documentElement.lang"
      )
      if (dir !== "rtl ar" || !(await noOverflow()))
        wrong.push(`${path} ${dir}`)
      const name = path === "/" ? "accueil" : path.slice(1)
      if (["accueil", "formations", "login"].includes(name))
        await shot(`12-arabe-${name}`)
    }
    assert.deepEqual(wrong, [])
  })

  await check("dark mode", async () => {
    await browser.goto("/")
    await browser.js(`localStorage.setItem("theme","dark")`)
    for (const path of ["/", "/chat", "/formations"]) {
      await browser.goto(path)
      assert.ok(
        await browser.js("document.documentElement.classList.contains('dark')"),
        path
      )
      await shot(
        `13-sombre${path === "/" ? "-accueil" : path.replace("/", "-")}`
      )
    }
    await browser.js(`localStorage.setItem("theme","light")`)
  })

  await check("reduced motion: pages still show their content", async () => {
    await browser.reducedMotion(true)
    for (const path of ["/", "/formations", "/chat"]) {
      await browser.goto(path)
      assert.ok(
        (await browser.js("document.querySelector('h1').innerText")).length > 0,
        path
      )
      assert.equal(
        await browser.js(
          "getComputedStyle(document.querySelector('h1')).opacity"
        ),
        "1",
        path
      )
    }
    await browser.reducedMotion(false)
  })

  await check("accessibility basics: names, labels, titles", async () => {
    const found = []
    for (const path of PUBLIC) {
      await browser.goto(path)
      for (const issue of await audit()) found.push(`${path}: ${issue}`)
    }
    assert.deepEqual(found, [])
  })

  await check("no JavaScript error", async () =>
    assert.deepEqual(browser.errors, [])
  )
} finally {
  await browser.close()
}
const failed = results.filter((ok) => !ok).length
console.log(`${results.length - failed}/${results.length} parcours réussis`)
process.exitCode = failed ? 1 : 0
