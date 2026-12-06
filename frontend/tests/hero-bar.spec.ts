import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"

import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Pasek bohaterów na dole każdego ekranu: kwadraty z ikonami bohaterów
// gracza (lista aktywna), licznik x/16, wyśrodkowany, przewijany.
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`
let token = ""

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
/** Usuwa bohaterów startowych (Mag i Tank), by test zaczynał od pustej drużyny. */
async function removeStartHeroes(request: APIRequestContext) {
  const headers = await adminHeaders()
  const active = await (
    await request.get(`${API}/game/lists/active`, {
      headers: { Authorization: `Bearer ${token}` },
    })
  ).json()
  for (const hero of active) {
    const r = await request.delete(`${API}/admin/game/characters/${hero.id}`, {
      headers,
    })
    expect(r.ok()).toBe(true)
  }
}

/** Dodaje graczowi count bohaterów do drużyny (klasy po kolei 1-6). */
async function addHeroes(request: APIRequestContext, count: number) {
  let playerId = 0
  await expect
    .poll(async () => {
      const r = await request.get(`${API}/game/player`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      playerId = r.ok() ? (await r.json()).id : 0
      return playerId
    })
    .toBeGreaterThan(0)
  await removeStartHeroes(request)
  const headers = await adminHeaders()
  for (let i = 0; i < count; i++) {
    const r = await request.post(
      `${API}/admin/game/players/${playerId}/characters`,
      { headers, data: { list_type: "active", class_id: (i % 6) + 1 } },
    )
    expect(r.ok()).toBe(true)
  }
}

const box = async (page: Page, testId: string) => {
  const b = await page.getByTestId(testId).boundingBox()
  if (!b) throw new Error(`brak ${testId}`)
  return b
}

test("Pasek jest na każdym ekranie", async ({ page }) => {
  for (const path of [
    "/",
    "/items",
    "/infirmary",
    "/psychiatric",
    "/arena",
    "/settings",
  ]) {
    await page.goto(path)
    await expect(page.getByTestId("hero-bar"), path).toBeVisible()
  }
})

test("Nowy gracz zaczyna z Magiem i Tankiem", async ({ page }) => {
  await page.goto("/")

  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 2/16")
  const avatars = page.getByTestId("hero")
  await expect(avatars).toHaveCount(2)
  await expect(avatars.nth(0)).toHaveAttribute("data-avatar", /^mag\/\d+$/)
  await expect(avatars.nth(1)).toHaveAttribute("data-avatar", /^tank\/\d+$/)
})

test("Bez bohaterów: licznik 0/16 i komunikat", async ({ page, request }) => {
  await addHeroes(request, 0) // tylko usuwa bohaterów startowych
  await page.goto("/")

  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 0/16")
  await expect(page.getByTestId("hero-bar")).toContainText(
    "Nie masz jeszcze bohaterów",
  )
  await expect(page.getByTestId("hero")).toHaveCount(0)
})

test("Trzech bohaterów: trzy kwadraty i licznik 3/16", async ({
  page,
  request,
}) => {
  await addHeroes(request, 3)
  await page.goto("/")

  await expect(page.getByTestId("hero")).toHaveCount(3)
  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 3/16")
})

test("Kwadraty są wyśrodkowane na pasku", async ({ page, request }) => {
  await addHeroes(request, 3)
  await page.goto("/")
  await expect(page.getByTestId("hero")).toHaveCount(3)

  const bar = await box(page, "hero-bar")
  const first = await page.getByTestId("hero").first().boundingBox()
  const last = await page.getByTestId("hero").last().boundingBox()
  if (!first || !last) throw new Error("brak kwadratów")
  const middle = (first.x + last.x + last.width) / 2
  expect(Math.abs(middle - (bar.x + bar.width / 2))).toBeLessThan(2)
})

test("Najechanie pokazuje imię, klasę, poziom, zdrowie i psychikę", async ({
  page,
  request,
}) => {
  await addHeroes(request, 1) // klasa 1: Tank
  await page.goto("/")

  await page.getByTestId("hero").hover()

  const stats = page.getByTestId("hero-stats")
  await expect(stats).toContainText("Tank, poziom 1")
  await expect(stats).toContainText("doświadczenie 0")
  await expect(stats.getByTestId("hero-bar-zdrowie")).toContainText("100/100")
  await expect(stats.getByTestId("hero-bar-psychika")).toContainText("100/100")
  // Tank nie ma many
  await expect(stats.getByTestId("hero-bar-mana")).toHaveCount(0)
})

test("Najechanie pokazuje statystyki bojowe zgodne z grą", async ({
  page,
  request,
}) => {
  await addHeroes(request, 1)
  await page.goto("/")
  const id = await page.getByTestId("hero").getAttribute("data-hero")
  const api = await (
    await request.get(`${API}/game/characters/${id}/combat-stats`, {
      headers: { Authorization: `Bearer ${token}` },
    })
  ).json()

  await page.getByTestId("hero").hover()

  const stats = page.getByTestId("hero-stats")
  const pl = (n: number) =>
    n.toLocaleString("pl-PL", { maximumFractionDigits: 1 })
  await expect(stats).toContainText(`Atak${pl(api.attack)}`)
  await expect(stats).toContainText(`Celność${pl(api.accuracy)}%`)
  await expect(stats).toContainText(`Obrona${pl(api.defense)}/75`)
  await expect(stats).toContainText(`Szybkość${pl(api.speed)}`)
  await expect(stats).toContainText("Brońpoziom 1")
  await expect(stats).toContainText("Pancerzpoziom 1")
  await expect(stats.getByTestId("hero-artifact")).toHaveText("brak")
})

test("Mag ma pasek many", async ({ page, request }) => {
  await addHeroes(request, 4) // klasy 1-4, czwarta to Mag
  await page.goto("/")
  await expect(page.getByTestId("hero")).toHaveCount(4)

  await page.getByTestId("hero").nth(3).hover()

  await expect(
    page.getByTestId("hero-stats").getByTestId("hero-bar-mana"),
  ).toBeVisible()
})

test("Założony artefakt: nazwa i obrona z bonusem", async ({
  page,
  request,
}) => {
  await addHeroes(request, 1)
  await page.goto("/")
  const id = await page.getByTestId("hero").getAttribute("data-hero")
  const headers = { Authorization: `Bearer ${token}` }
  const before = await (
    await request.get(`${API}/game/characters/${id}/combat-stats`, { headers })
  ).json()
  // urodzony w styczniu: Amulet Strażnika Krypt (obrona +8)
  const [amulet] = await (
    await request.get(`${API}/game/artifacts`, { headers })
  ).json()
  const r = await request.put(`${API}/game/characters/${id}/artifact`, {
    headers,
    data: { artifact_id: amulet.artifact.id },
  })
  expect(r.ok()).toBe(true)
  await page.reload()

  await page.getByTestId("hero").hover()

  const stats = page.getByTestId("hero-stats")
  await expect(stats.getByTestId("hero-artifact")).toHaveText(
    "Amulet Strażnika Krypt",
  )
  await expect(stats).toContainText(`Obrona${before.defense + 8}/75`)
})

test("16 bohaterów na wąskim ekranie: pasek się przewija", async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 1000, height: 800 })
  await addHeroes(request, 16)
  await page.goto("/")
  await expect(page.getByTestId("hero")).toHaveCount(16)
  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 16/16")
  // 16 bohaterów (po 2-3 z każdej klasy): każdy z inną grafiką
  const all = await page
    .getByTestId("hero")
    .evaluateAll((els) => els.map((e) => e.getAttribute("data-avatar")))
  expect(new Set(all).size).toBe(16)

  const scroll = page.getByTestId("hero-scroll")
  const [scrollWidth, clientWidth] = await scroll.evaluate((e) => [
    e.scrollWidth,
    e.clientWidth,
  ])
  expect(scrollWidth).toBeGreaterThan(clientWidth)

  // ostatni kwadrat poza widokiem, po przewinięciu widoczny
  const last = page.getByTestId("hero").last()
  await expect(last).not.toBeInViewport({ ratio: 1 })
  await scroll.evaluate((e) => e.scrollTo({ left: e.scrollWidth }))
  await expect(last).toBeInViewport({ ratio: 1 })
  // strona nie jest szersza niż okno (przewija się tylko pasek)
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(1000)
})

test("Pasek nie zasłania szuflad ekwipunku", async ({ page }) => {
  await page.goto("/items")

  const bar = await box(page, "hero-bar")
  const lastDrawer = await box(page, "hotspot-23")
  expect(lastDrawer.y + lastDrawer.height).toBeLessThanOrEqual(bar.y)
})

test("Każdy bohater ma awatar ze swojej klasy (1-16)", async ({
  page,
  request,
}) => {
  await addHeroes(request, 12) // klasy 1-6, każda dwa razy
  await page.goto("/")
  await expect(page.getByTestId("hero")).toHaveCount(12)

  const avatars = await page
    .getByTestId("hero")
    .evaluateAll((els) => els.map((e) => e.getAttribute("data-avatar")))
  const folders = ["tank", "uzdrowiciel", "lowca", "mag", "berserk", "kleryk"]
  avatars.forEach((avatar, i) => {
    const [folder, number] = (avatar ?? "").split("/")
    expect(folder, `bohater ${i}`).toBe(folders[i % 6])
    expect(Number(number)).toBeGreaterThanOrEqual(1)
    expect(Number(number)).toBeLessThanOrEqual(16)
  })
  // żadne dwa bohaterowie nie mają tej samej grafiki
  expect(new Set(avatars).size).toBe(avatars.length)
  // po odświeżeniu te same awatary
  await page.reload()
  await expect(page.getByTestId("hero")).toHaveCount(12)
  expect(
    await page
      .getByTestId("hero")
      .evaluateAll((els) => els.map((e) => e.getAttribute("data-avatar"))),
  ).toEqual(avatars)
})
