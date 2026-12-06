import { expect, test } from "@playwright/test"

// Efekty dźwiękowe (src/lib/sound.ts): pliki w sounds/effects, głośność
// z suwaka „Efekty”.

for (const file of ["luk", "miecz", "magia"])
  test(`Plik dźwięku ${file}.mp3 istnieje`, async ({ request }) => {
    const r = await request.get(`/assets/sounds/effects/${file}.mp3`)
    expect(r.status()).toBe(200)
    expect(r.headers()["content-type"]).toContain("audio")
  })

type Log = { effect: string; volume: number }[]

test.describe("Odtwarzanie", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      ;(window as unknown as { __forceSound: boolean }).__forceSound = true
    })
  })

  const play = (page: import("@playwright/test").Page) =>
    page.evaluate(async () => {
      const path = "/src/lib/sound.ts"
      const m = (await import(/* @vite-ignore */ path)) as {
        playEffect: (effect: string) => void
      }
      m.playEffect("bow")
      return (window as unknown as { __soundLog: Log }).__soundLog
    })

  test("Łuk gra z głośnością suwaka Efekty", async ({ page }) => {
    await page.goto("/settings")
    await page.getByRole("tab", { name: "Dźwięk" }).click()
    await page.getByLabel("Efekty", { exact: true }).fill("30")
    expect(await play(page)).toEqual([{ effect: "bow", volume: 0.3 }])
    await page.getByLabel("Efekty", { exact: true }).fill("90")
    const log = await play(page)
    expect(log[log.length - 1]).toEqual({ effect: "bow", volume: 0.9 })
    await page.evaluate(() => localStorage.removeItem("game-volume"))
  })

  test("Plik dekoduje się w przeglądarce", async ({ page }) => {
    await page.goto("/settings")
    const seconds = await page.evaluate(async () => {
      const data = await (
        await fetch("/assets/sounds/effects/luk.mp3")
      ).arrayBuffer()
      return (await new AudioContext().decodeAudioData(data)).duration
    })
    expect(seconds).toBeGreaterThan(0)
  })
})

test("Bez __forceSound przeglądarka testów nic nie gra", async ({ page }) => {
  await page.goto("/settings")
  const log = await page.evaluate(async () => {
    const path = "/src/lib/sound.ts"
    const m = (await import(/* @vite-ignore */ path)) as {
      playEffect: (effect: string) => void
    }
    m.playEffect("bow")
    return (window as unknown as { __soundLog?: Log }).__soundLog ?? null
  })
  expect(log).toBeNull()
})
