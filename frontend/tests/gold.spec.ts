import { expect, test } from "@playwright/test"

import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Licznik złota w prawym górnym rogu każdego ekranu.
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`
let token = ""
const auth = () => ({ Authorization: `Bearer ${token}` })

test.beforeEach(async ({ page, request }) => {
  const email = randomEmail()
  const password = randomPassword()
  await request.post(`${API}/users/signup`, {
    data: { email, password, birth_date: "1990-01-01" },
  })
  await logInUser(page, email, password)
  token =
    (await page.evaluate(() => localStorage.getItem("access_token"))) ?? ""
})

async function playerId(request: import("@playwright/test").APIRequestContext) {
  let id = 0
  await expect
    .poll(async () => {
      const r = await request.get(`${API}/game/player`, { headers: auth() })
      id = r.ok() ? (await r.json()).id : 0
      return id
    })
    .toBeGreaterThan(0)
  return id
}

test("Licznik złota jest na każdym ekranie", async ({ page }) => {
  for (const path of [
    "/",
    "/items",
    "/infirmary",
    "/psychiatric",
    "/blacksmith",
    "/tavern",
    "/arena",
    "/expedition",
    "/settings",
  ]) {
    await page.goto(path)
    await expect(page.getByTestId("gold"), path).toBeVisible()
    await expect(page.getByTestId("gold-amount"), path).toHaveText("1000")
  }
})

test("Licznik jest na górze, w prawym rogu", async ({ page }) => {
  await page.goto("/arena")
  const gold = await page.getByTestId("gold").boundingBox()
  const viewport = page.viewportSize()
  if (!gold || !viewport) throw new Error("brak licznika")
  expect(gold.y).toBeLessThan(64)
  expect(gold.x + gold.width).toBeGreaterThan(viewport.width - 100)
})

test("Duże kwoty z odstępami tysięcy", async ({ page, request }) => {
  const id = await playerId(request)
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: 999_000 }, // limit jednego przyznania: 1 000 000
  })
  await page.goto("/")
  // 1000 + 999 000 = 1 000 000 (pl-PL: odstępy tysięcy od 5 cyfr)
  await expect(page.getByTestId("gold-amount")).toHaveText(/^1\s000\s000$/)
})

test("Odblokowanie łóżka od razu zmniejsza złoto", async ({
  page,
  request,
}) => {
  const id = await playerId(request)
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: 10_000 },
  })
  await page.goto("/infirmary")
  await expect(page.getByTestId("gold-amount")).toHaveText(/^11\s000$/)

  await page.getByRole("button", { name: "Odblokuj" }).click()

  // pierwsze odblokowanie kosztuje 7 500 złota
  await expect(page.getByTestId("gold-amount")).toHaveText("3500") // pl-PL: 4 cyfry bez odstępu
})

test("Złoto dodane z zewnątrz widać po powrocie do okna", async ({
  page,
  request,
}) => {
  test.slow() // czeka 10 s, aż dane będą nieświeże
  await page.goto("/")
  await expect(page.getByTestId("gold-amount")).toHaveText("1000")
  const id = await playerId(request)
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: 500 },
  })

  // dane nieświeże po 10 s; powrót do okna wczytuje je od nowa
  await page.waitForTimeout(10_500)
  await page.evaluate(() => window.dispatchEvent(new Event("visibilitychange")))

  await expect(page.getByTestId("gold-amount")).toHaveText("1500")
})

test("Licznik nie blokuje szuflad pod nagłówkiem", async ({ page }) => {
  await page.goto("/items")
  const drawer = page.getByTestId("hotspot-0")
  await drawer.hover()
  await expect
    .poll(() => drawer.evaluate((e) => getComputedStyle(e).backgroundColor))
    .not.toBe("rgba(0, 0, 0, 0)")
})
