import { expect, type Page, test } from "@playwright/test"

import { randomEmail, randomPassword } from "./utils/random"
import { logInUser, logOutUser } from "./utils/user"

// Głos z wprowadzeniem (sounds/wprowadzenie.mp3): tylko przy pierwszym
// logowaniu do gry, głośność z suwaka „Mowa”, muzyka ściszona na ten czas.

type Voice = { src: string; playing: boolean; ended: boolean; volume: number }
const voice = (page: Page) =>
  page.evaluate(() => {
    const v = (window as unknown as { __voice?: Voice }).__voice
    return v ? { ...v } : null
  }) as Promise<Voice | null>
const musicGain = (page: Page) =>
  page.evaluate(
    () =>
      (window as unknown as { __gameMusic?: { gain: GainNode } }).__gameMusic
        ?.gain.gain.value ?? null,
  )

test.use({ storageState: { cookies: [], origins: [] } })

// w testach mowa i muzyka są domyślnie wyłączone: tu włączone
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as {
      __forceVoice: boolean
      __forceMusic: boolean
    }
    w.__forceVoice = true
    w.__forceMusic = true
  })
})

const API = `${process.env.VITE_API_URL}/api/v1`

async function newAccount(page: Page) {
  const email = randomEmail()
  const password = randomPassword()
  await page.request.post(`${API}/users/signup`, {
    data: { email, password, birth_date: "1990-01-01" },
  })
  return { email, password }
}

test("Plik wprowadzenia istnieje", async ({ request }) => {
  const r = await request.get("/assets/sounds/wprowadzenie.mp3")
  expect(r.status()).toBe(200)
  expect(r.headers()["content-type"]).toContain("audio")
})

test("Pierwsze logowanie: gra wprowadzenie, muzyka ściszona", async ({
  page,
}) => {
  const { email, password } = await newAccount(page)
  await logInUser(page, email, password)
  await expect
    .poll(async () => (await voice(page))?.src)
    .toBe("/assets/sounds/wprowadzenie.mp3")
  await expect.poll(async () => (await voice(page))?.playing).toBe(true)
  expect((await voice(page))?.ended).toBe(false)
  // muzyka (domyślnie 60%) przycicha pod głosem
  await expect.poll(() => musicGain(page)).toBeLessThan(0.3)
})

test("Kolejne logowanie tego samego gracza: bez wprowadzenia", async ({
  page,
}) => {
  const { email, password } = await newAccount(page)
  await logInUser(page, email, password)
  await expect.poll(async () => (await voice(page))?.src).toBeTruthy()
  await logOutUser(page)
  // nowa strona bez stanu poprzedniej
  await page.reload()
  await logInUser(page, email, password)
  await page.waitForTimeout(1500)
  expect(await voice(page)).toBeNull()
})

test("Głośność wprowadzenia z suwaka Mowa, zmiana od razu", async ({
  page,
}) => {
  const { email, password } = await newAccount(page)
  await logInUser(page, email, password)
  await expect.poll(async () => (await voice(page))?.playing).toBe(true)
  expect((await voice(page))?.volume).toBe(0.8)
  // do ustawień bez przeładowania strony (głos dalej gra)
  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: /ustawienia|settings/i }).click()
  await page.getByRole("tab", { name: "Dźwięk" }).click()
  await page.getByLabel("Mowa", { exact: true }).fill("30")
  await expect.poll(async () => (await voice(page))?.volume).toBe(0.3)
  expect((await voice(page))?.playing).toBe(true)
  await page.evaluate(() => localStorage.removeItem("game-volume"))
})
