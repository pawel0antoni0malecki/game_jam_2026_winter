import { expect, type Page, test } from "@playwright/test"

// Muzyka tła: zapętlony plik sounds/music/tlo.mp3 od startu gry, głośność
// z suwaka „Tło” w Ustawieniach.

type Music = { playing: boolean; loop: boolean; volume: number; src: string }
const music = (page: Page) =>
  page.evaluate(() => {
    const m = (window as unknown as { __music?: Music }).__music
    return m ? { ...m } : null
  }) as Promise<Music | null>

// w testach muzyka jest domyślnie wyłączona (BackgroundMusic): tu włączona
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    ;(window as unknown as { __forceMusic: boolean }).__forceMusic = true
  })
})

test("Plik muzyki tła istnieje", async ({ request }) => {
  const r = await request.get("/assets/sounds/music/tlo.mp3")
  expect(r.status()).toBe(200)
  expect(r.headers()["content-type"]).toContain("audio")
})

test.describe("Bez logowania", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Muzyka gra od startu gry (już na ekranie logowania), w pętli", async ({
    page,
  }) => {
    await page.goto("/login")
    // pobrana raz w całości: strona dochodzi do spokoju sieci
    await page.waitForLoadState("networkidle")
    await expect
      .poll(async () => (await music(page))?.src)
      .toMatch(/\/assets\/sounds\/music\/tlo\.mp3$/)
    expect((await music(page))?.loop).toBe(true)
    // przeglądarka może czekać na pierwsze działanie użytkownika
    await page.mouse.click(5, 5)
    await expect.poll(async () => (await music(page))?.playing).toBe(true)
  })
})

test("Muzyka nie zaczyna się od nowa przy zmianie ekranu", async ({ page }) => {
  await page.goto("/")
  await page.mouse.click(600, 5)
  await expect.poll(async () => (await music(page))?.playing).toBe(true)
  await page.evaluate(() => {
    ;(window as unknown as { __first: unknown }).__first = (
      window as unknown as { __music: unknown }
    ).__music
  })
  await page.locator('[data-sidebar=menu-button][href="/tavern"]').click()
  await expect(page).toHaveURL(/\/tavern$/)
  expect(
    await page.evaluate(() => {
      const w = window as unknown as { __first: unknown; __music: unknown }
      return w.__first === w.__music
    }),
  ).toBe(true)
  expect((await music(page))?.playing).toBe(true)
})

/** Rzeczywista głośność wyjścia muzyki (węzeł głośności Web Audio). */
const gain = (page: Page) =>
  page.evaluate(
    () =>
      (
        window as unknown as {
          __gameMusic?: { gain: GainNode }
        }
      ).__gameMusic?.gain.gain.value ?? null,
  )

test("Głośność z suwaka Tło, zmiana słyszalna od razu", async ({ page }) => {
  await page.goto("/settings")
  await page.evaluate(() =>
    localStorage.setItem(
      "game-volume",
      JSON.stringify({ effects: 80, music: 25, voice: 80 }),
    ),
  )
  await page.reload()
  await expect.poll(async () => (await music(page))?.volume).toBe(0.25)

  await page.getByRole("tab", { name: "Dźwięk" }).click()
  await expect.poll(() => gain(page)).toBeCloseTo(0.25, 5)
  // muzyka gra
  await page.mouse.click(600, 5)
  await expect.poll(async () => (await music(page))?.playing).toBe(true)

  await page.getByLabel("Tło", { exact: true }).fill("70")
  await expect.poll(async () => (await music(page))?.volume).toBe(0.7)
  await expect.poll(() => gain(page)).toBeCloseTo(0.7, 5)
  // inne suwaki nie ruszają muzyki
  await page.getByLabel("Efekty", { exact: true }).fill("10")
  await page.getByLabel("Mowa", { exact: true }).fill("0")
  expect((await music(page))?.volume).toBe(0.7)
  expect(await gain(page)).toBeCloseTo(0.7, 5)
  await page.getByLabel("Tło", { exact: true }).fill("0")
  await expect.poll(async () => (await music(page))?.volume).toBe(0)
  await expect.poll(() => gain(page)).toBe(0)
  await page.evaluate(() => localStorage.removeItem("game-volume"))
})

test.describe("Inne testy", () => {
  test("Bez __forceMusic przeglądarka testów nie ładuje muzyki", async ({
    browser,
  }) => {
    const page = await browser.newPage({ storageState: undefined })
    let fetched = false
    page.on("request", (r) => {
      if (r.url().includes("/assets/sounds/music/")) fetched = true
    })
    await page.goto("/login")
    await page.mouse.click(5, 5)
    await page.waitForTimeout(500)
    expect(fetched).toBe(false)
    expect(await music(page)).toBeNull()
    await page.close()
  })
})

test("Po zmianie ekranów suwak nadal steruje tą samą muzyką", async ({
  page,
}) => {
  await page.goto("/settings")
  await page.mouse.click(600, 5)
  await expect.poll(async () => (await music(page))?.playing).toBe(true)
  const first = await page.evaluate(() => {
    const w = window as unknown as { __gameMusic: { context: AudioContext } }
    ;(w as unknown as { __ctx: AudioContext }).__ctx = w.__gameMusic.context
    return w.__gameMusic.context.state
  })
  expect(first).toBe("running")
  // przejście po ekranach (ponowne zamontowanie komponentów) nie tworzy
  // drugiego odtwarzacza
  await page.locator('[data-sidebar=menu-button][href="/tavern"]').click()
  await page.goto("/settings")
  await page.getByRole("tab", { name: "Dźwięk" }).click()
  await page.getByLabel("Tło", { exact: true }).fill("40")
  await expect.poll(() => gain(page)).toBeCloseTo(0.4, 5)
  await page.evaluate(() => localStorage.removeItem("game-volume"))
})
