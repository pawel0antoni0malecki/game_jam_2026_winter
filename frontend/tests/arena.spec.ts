import {
  type APIRequestContext,
  expect,
  type Locator,
  type Page,
  test,
} from "@playwright/test"

import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Arena: 4 pola na bohaterów (lista "expedition", miejsca 1-4) i czerwony
// napis „Walcz”. Bohaterów przeciąga się z paska na pola i z powrotem.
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

const auth = () => ({ Authorization: `Bearer ${token}` })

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

async function addHeroes(request: APIRequestContext, count: number) {
  let playerId = 0
  await expect
    .poll(async () => {
      const r = await request.get(`${API}/game/player`, { headers: auth() })
      playerId = r.ok() ? (await r.json()).id : 0
      return playerId
    })
    .toBeGreaterThan(0)
  await removeStartHeroes(request)
  const headers = await adminHeaders()
  for (let i = 0; i < count; i++) {
    await request.post(`${API}/admin/game/players/${playerId}/characters`, {
      headers,
      data: { list_type: "active", class_id: (i % 6) + 1 },
    })
  }
}

/** Miejsca na arenie z API: id bohatera -> miejsce 1-4. */
async function arenaInApi(request: APIRequestContext) {
  const heroes = await (
    await request.get(`${API}/game/lists/expedition`, { headers: auth() })
  ).json()
  const places: Record<number, number> = {}
  for (const h of heroes) {
    const d = await (
      await request.get(`${API}/game/characters/${h.id}`, { headers: auth() })
    ).json()
    places[h.id] = d.position
  }
  return places
}

const drag = async (
  page: Page,
  from: Locator,
  to: Locator | { x: number; y: number },
) => {
  const a = await from.boundingBox()
  if (!a) throw new Error("brak źródła")
  let end = to as { x: number; y: number }
  if (!("x" in to)) {
    const b = await to.boundingBox()
    if (!b) throw new Error("brak celu")
    end = { x: b.x + b.width / 2, y: b.y + b.height / 2 }
  }
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2)
  await page.mouse.down()
  await page.mouse.move(end.x, end.y, { steps: 10 })
  await page.mouse.up()
}

const barHeroes = (page: Page) =>
  page.getByTestId("hero-bar").getByTestId("hero")
const slot = (page: Page, i: number) => page.getByTestId(`arena-slot-${i}`)

test("Cztery puste pola i czerwony napis Walcz", async ({ page }) => {
  await page.goto("/arena")

  for (const i of [0, 1, 2, 3]) {
    await expect(slot(page, i)).toContainText(`Pole ${i + 1}`)
  }
  const fight = page.getByTestId("fight-button")
  await expect(fight).toHaveText("Walcz")
  const color = await fight.evaluate((e) => getComputedStyle(e).color)
  const [r, g, b] = color.match(/\d+/g)?.map(Number) ?? []
  expect(r).toBeGreaterThan(150) // czerwony
  expect(g).toBeLessThan(80)
  expect(b).toBeLessThan(80)
  // pod polami
  const slotBox = await slot(page, 0).boundingBox()
  const fightBox = await fight.boundingBox()
  expect(fightBox?.y ?? 0).toBeGreaterThan(
    (slotBox?.y ?? 0) + (slotBox?.height ?? 0),
  )
})

test("Walcz bez bohaterów: komunikat", async ({ page }) => {
  await page.goto("/arena")

  await page.getByTestId("fight-button").click()

  await expect(
    page.getByText("Umieść na arenie co najmniej jednego bohatera"),
  ).toBeVisible()
})

test("Bohater z paska na pole: staje na nim i znika z paska", async ({
  page,
  request,
}) => {
  await addHeroes(request, 3)
  await page.goto("/arena")
  await expect(barHeroes(page)).toHaveCount(3)
  const id = Number(await barHeroes(page).first().getAttribute("data-hero"))

  await drag(page, barHeroes(page).first(), slot(page, 1))

  await expect(slot(page, 1)).toHaveAttribute("data-hero", String(id))
  await expect(barHeroes(page)).toHaveCount(2)
  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 2/16")
  await expect.poll(() => arenaInApi(request)).toEqual({ [id]: 2 })
  // po odświeżeniu nadal na polu 2
  await page.reload()
  await expect(slot(page, 1)).toHaveAttribute("data-hero", String(id))
})

test("Z pola na inne wolne pole: przechodzi tam", async ({ page, request }) => {
  await addHeroes(request, 1)
  await page.goto("/arena")
  await drag(page, barHeroes(page).first(), slot(page, 0))
  await expect(slot(page, 0)).toHaveAttribute("data-hero", /\d+/)
  const id = await slot(page, 0).getAttribute("data-hero")

  await drag(page, slot(page, 0).getByTestId("hero"), slot(page, 3))

  await expect(slot(page, 3)).toHaveAttribute("data-hero", id ?? "")
  await expect(slot(page, 0)).not.toHaveAttribute("data-hero")
  await expect.poll(() => arenaInApi(request)).toEqual({ [Number(id)]: 4 })
})

test("Dwa pola z bohaterami: zamieniają się miejscami", async ({
  page,
  request,
}) => {
  await addHeroes(request, 2)
  await page.goto("/arena")
  await drag(page, barHeroes(page).first(), slot(page, 0))
  await expect(barHeroes(page)).toHaveCount(1)
  await drag(page, barHeroes(page).first(), slot(page, 2))
  await expect(barHeroes(page)).toHaveCount(0)
  await expect(slot(page, 2)).toHaveAttribute("data-hero", /\d+/)
  const a = await slot(page, 0).getAttribute("data-hero")
  const b = await slot(page, 2).getAttribute("data-hero")

  await drag(page, slot(page, 0).getByTestId("hero"), slot(page, 2))

  await expect(slot(page, 0)).toHaveAttribute("data-hero", b ?? "")
  await expect(slot(page, 2)).toHaveAttribute("data-hero", a ?? "")
})

test("Z paska na zajęte pole: nic się nie zmienia", async ({
  page,
  request,
}) => {
  await addHeroes(request, 2)
  await page.goto("/arena")
  await drag(page, barHeroes(page).first(), slot(page, 0))
  await expect(slot(page, 0)).toHaveAttribute("data-hero", /\d+/)
  const onSlot = await slot(page, 0).getAttribute("data-hero")

  await drag(page, barHeroes(page).first(), slot(page, 0))

  await expect(slot(page, 0)).toHaveAttribute("data-hero", onSlot ?? "")
  await expect(barHeroes(page)).toHaveCount(1)
})

test("Z pola poza pola: wraca na pasek", async ({ page, request }) => {
  await addHeroes(request, 1)
  await page.goto("/arena")
  await drag(page, barHeroes(page).first(), slot(page, 0))
  await expect(barHeroes(page)).toHaveCount(0)

  // lewy pasek, poza polami areny
  await drag(page, slot(page, 0).getByTestId("hero"), { x: 120, y: 400 })

  await expect(barHeroes(page)).toHaveCount(1)
  await expect(slot(page, 0)).not.toHaveAttribute("data-hero")
  await expect.poll(() => arenaInApi(request)).toEqual({})
})
