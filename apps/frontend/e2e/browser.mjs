// A very small Chrome DevTools client, so the browser tests need no extra dependency.
import { spawn } from "node:child_process"
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { dirname, join } from "node:path"

const CHROME =
  process.env.CHROME_PATH ??
  (process.platform === "win32"
    ? "C:/Program Files/Google/Chrome/Application/chrome.exe"
    : "google-chrome")
const PORT = 9333

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

export async function openBrowser(base) {
  const profile = mkdtempSync(join(tmpdir(), "smartcampus-e2e-"))
  const chrome = spawn(CHROME, [
    "--headless=new",
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${profile}`,
    "--window-size=1280,900",
    "--no-first-run",
    ...(process.env.CI ? ["--no-sandbox"] : []),
    "about:blank",
  ])
  let page
  for (let i = 0; i < 40 && !page; i++) {
    await sleep(500)
    try {
      const list = await (
        await fetch(`http://127.0.0.1:${PORT}/json/list`)
      ).json()
      page = list.find((target) => target.type === "page")
    } catch {
      // not listening yet
    }
  }
  if (!page) throw new Error("Chrome introuvable (CHROME_PATH)")
  const socket = new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((resolve) => (socket.onopen = resolve))
  let id = 0
  const waiting = new Map()
  const errors = []
  socket.onmessage = (event) => {
    const message = JSON.parse(event.data)
    if (message.id) waiting.get(message.id)?.(message)
    else if (message.method === "Runtime.exceptionThrown")
      errors.push(message.params.exceptionDetails.text)
  }
  const send = (method, params = {}) =>
    new Promise((resolve) => {
      waiting.set(++id, resolve)
      socket.send(JSON.stringify({ id, method, params }))
    })
  await send("Page.enable")
  await send("Runtime.enable")

  const js = async (expression) =>
    (
      await send("Runtime.evaluate", {
        expression,
        awaitPromise: true,
        returnByValue: true,
      })
    ).result.result.value

  const until = async (expression, seconds = 30) => {
    for (let i = 0; i < seconds * 20; i++) {
      if (await js(expression)) return
      await sleep(50)
    }
    throw new Error(`délai dépassé : ${expression}`)
  }

  /** Types into a React field. */
  const fill = (selector, value) =>
    js(`(()=>{const field=document.querySelector(${JSON.stringify(selector)});
      const proto=Object.getPrototypeOf(field);
      Object.getOwnPropertyDescriptor(proto,"value").set.call(field,${JSON.stringify(value)});
      field.dispatchEvent(new Event("input",{bubbles:true}));return true})()`)

  return {
    errors,
    clearCookies: () => send("Network.clearBrowserCookies"),
    reducedMotion: (on) =>
      send("Emulation.setEmulatedMedia", {
        features: [
          { name: "prefers-reduced-motion", value: on ? "reduce" : "" },
        ],
      }),
    js,
    until,
    fill,
    async goto(path, locale = "fr") {
      await send("Network.setCookie", {
        name: "locale",
        value: locale,
        url: base,
      })
      await send("Page.navigate", { url: base + path })
      await sleep(300)
      await until("document.readyState === 'complete'")
      await sleep(1200) // hydration
    },
    async resize(width, height) {
      await send("Emulation.setDeviceMetricsOverride", {
        width,
        height,
        deviceScaleFactor: 1,
        mobile: width < 600,
      })
      await sleep(500)
    },
    async shot(file) {
      const { result } = await send("Page.captureScreenshot", { format: "png" })
      mkdirSync(dirname(file), { recursive: true })
      writeFileSync(file, Buffer.from(result.data, "base64"))
    },
    async close() {
      await send("Browser.close").catch(() => {})
      chrome.kill()
    },
  }
}
