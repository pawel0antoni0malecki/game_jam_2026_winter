import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"

import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Karczma: przewijana lista kart (CV) z postaciami do zwerbowania,
// na dole każdej karty cena werbunku.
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

async function playerId(request: APIRequestContext) {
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

const recruitsInApi = async (request: APIRequestContext) =>
  (
    await (
      await request.get(`${API}/game/lists/recruitment`, { headers: auth() })
    ).json()
  ).map((h: { id: number }) => h.id)

const cards = (page: Page) => page.getByTestId("recruit-card")

test("Karty postaci z karczmy, z ceną werbunku na dole", async ({
  page,
  request,
}) => {
  await playerId(request)
  const ids = await recruitsInApi(request)
  await page.goto("/tavern")

  await expect(cards(page)).toHaveCount(ids.length)
  expect(
    await cards(page).evaluateAll((els) =>
      els.map((e) => Number(e.getAttribute("data-hero"))),
    ),
  ).toEqual(ids)
  const card = cards(page).first()
  await expect(card.getByTestId("recruit-name")).not.toBeEmpty()
  await expect(card.getByTestId("recruit-class")).toHaveText(/, poziom 1$/)
  await expect(card).toContainText("Zdrowie")
  await expect(card).toContainText("Atak")
  await expect(card.getByTestId("recruit-skills").locator("li")).toHaveCount(4)
  await expect(card.getByTestId("recruit-price")).toHaveText(
    "Cena werbunku: 1000 złota",
  )
  // cena na samym dole karty
  const price = await card.getByTestId("recruit-price").boundingBox()
  // widoczny obszar umiejętności (przewijany w karcie)
  const skills = await card.locator("[data-vscroll]").boundingBox()
  const box = await card.boundingBox()
  if (!price || !skills || !box) throw new Error("brak karty")
  expect(price.y).toBeGreaterThan(skills.y + skills.height)
  expect(box.y + box.height - (price.y + price.height)).toBeLessThan(20)
})

/** Karczma poziom 3 i nowi kandydaci: 8 kart. */
async function eightRecruits(request: APIRequestContext) {
  const id = await playerId(request)
  const headers = await adminHeaders()
  await request.put(`${API}/admin/game/players/${id}/buildings/tavern`, {
    headers,
    data: { level: 3 },
  })
  await request.post(`${API}/admin/game/players/${id}/recruitment/refresh`, {
    headers,
  })
}

const scrollLeft = (page: Page) =>
  page.getByTestId("recruits-scroll").evaluate((e) => e.scrollLeft)

test("Karty leżą obok siebie i lista przewija się w bok", async ({
  page,
  request,
}) => {
  await eightRecruits(request)
  await page.goto("/tavern")
  await expect(cards(page)).toHaveCount(8)

  // obok siebie: ta sama wysokość, kolejne dalej w prawo
  const first = await cards(page).nth(0).boundingBox()
  const second = await cards(page).nth(1).boundingBox()
  if (!first || !second) throw new Error("brak kart")
  expect(Math.abs(first.y - second.y)).toBeLessThan(1)
  expect(second.x).toBeGreaterThan(first.x + first.width)

  const scroll = page.getByTestId("recruits-scroll")
  const [scrollWidth, clientWidth, scrollHeight, clientHeight] =
    await scroll.evaluate((e) => [
      e.scrollWidth,
      e.clientWidth,
      e.scrollHeight,
      e.clientHeight,
    ])
  expect(scrollWidth).toBeGreaterThan(clientWidth)
  expect(scrollHeight).toBeLessThanOrEqual(clientHeight) // nie w pionie
  const last = cards(page).last()
  await expect(last).not.toBeInViewport({ ratio: 1 })
  await scroll.evaluate((e) => e.scrollTo({ left: e.scrollWidth }))
  await expect(last.getByTestId("recruit-price")).toBeInViewport()
  await expect(last.getByTestId("recruit-button")).toBeInViewport()
  // strona się nie przewija: tylko lista
  expect(
    await page.evaluate(
      () =>
        document.documentElement.scrollHeight <= window.innerHeight &&
        document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true)
})

test("Kółko myszy przesuwa listę z prawej do lewej", async ({
  page,
  request,
}) => {
  await eightRecruits(request)
  await page.goto("/tavern")
  await expect(cards(page)).toHaveCount(8)
  const header = await page.getByText("Do zwerbowania").boundingBox()
  const box = await page.getByTestId("recruits-scroll").boundingBox()
  if (!box || !header) throw new Error("brak listy")
  // nad odstępem między kartami (u góry karty: portret i imię)
  await page.mouse.move(box.x + box.width / 2, box.y + 40)

  await page.mouse.wheel(0, 400)
  await expect.poll(() => scrollLeft(page)).toBeGreaterThan(300)
  await page.mouse.wheel(0, -400)
  await expect.poll(() => scrollLeft(page)).toBe(0)
})

test("Przeciąganie myszą przesuwa listę", async ({ page, request }) => {
  await eightRecruits(request)
  await page.goto("/tavern")
  await expect(cards(page)).toHaveCount(8)
  const box = await page.getByTestId("recruits-scroll").boundingBox()
  if (!box) throw new Error("brak listy")
  const y = box.y + 40

  // chwyt z prawej, puszczenie bardziej z lewej: lista jedzie w lewo
  await page.mouse.move(box.x + box.width - 60, y)
  await page.mouse.down()
  await page.mouse.move(box.x + 60, y, { steps: 10 })
  await page.mouse.up()

  await expect.poll(() => scrollLeft(page)).toBeGreaterThan(box.width / 2)
})

test("Przycisk Zwerbuj działa w przesuniętej liście", async ({
  page,
  request,
}) => {
  await eightRecruits(request)
  await page.goto("/tavern")
  await expect(cards(page)).toHaveCount(8)
  await page
    .getByTestId("recruits-scroll")
    .evaluate((e) => e.scrollTo({ left: e.scrollWidth }))
  const last = cards(page).last()
  const id = await last.getAttribute("data-hero")

  await last.getByTestId("recruit-button").click()

  await expect(
    page.locator(`[data-testid="recruit-card"][data-hero="${id}"]`),
  ).toHaveCount(0)
  await expect(cards(page)).toHaveCount(7)
})

test("Zwerbuj: postać dołącza do drużyny, złoto maleje", async ({
  page,
  request,
}) => {
  await playerId(request)
  await page.goto("/tavern")
  await expect(cards(page)).toHaveCount(2)
  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 2/16")
  const id = (await cards(page).first().getAttribute("data-hero")) ?? ""
  const name = await cards(page)
    .first()
    .getByTestId("recruit-name")
    .textContent()

  await cards(page).first().getByTestId("recruit-button").click()

  await expect(page.getByText(`${name} dołącza do drużyny`)).toBeVisible()
  await expect(cards(page)).toHaveCount(1)
  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 3/16")
  await expect(
    page.getByTestId("hero-bar").locator(`[data-hero="${id}"]`),
  ).toBeVisible()
  await expect(page.getByTestId("gold-amount")).toHaveText("0")
  expect(await recruitsInApi(request)).not.toContain(Number(id))
})

test("Za mało złota: przycisk wyłączony z komunikatem", async ({
  page,
  request,
}) => {
  const id = await playerId(request)
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: -1 },
  })
  await page.goto("/tavern")
  await expect(page.getByTestId("gold-amount")).toHaveText("999")

  const card = cards(page).first()
  await expect(card.getByTestId("recruit-button")).toBeDisabled()
  await expect(page.getByTestId("recruit-blocked").first()).toHaveText(
    "Za mało złota",
  )
  await card.getByTestId("recruit-button").click({ force: true })
  await expect(cards(page)).toHaveCount(2)
})

test("Pusta karczma: komunikat", async ({ page, request }) => {
  const id = await playerId(request)
  // dwa werbunki: 2000 złota
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: 1000 },
  })
  for (const recruit of await recruitsInApi(request)) {
    await request.post(`${API}/game/characters/${recruit}/recruit`, {
      headers: auth(),
    })
  }
  await page.goto("/tavern")

  await expect(page.getByTestId("recruits-empty")).toBeVisible()
  await expect(cards(page)).toHaveCount(0)
})

// --- rozbudowa karczmy (ostatnia karta) ----------------------------------------------

const upgradeCard = (page: Page) => page.getByTestId("tavern-upgrade-card")

test("Ostatnia karta: rozbudowa karczmy z ceną", async ({ page, request }) => {
  await playerId(request)
  await page.goto("/tavern")
  await expect(cards(page)).toHaveCount(2)

  // ostatnia na liście, za kartami postaci
  await expect
    .poll(() =>
      page
        .getByTestId("recruits-scroll")
        .evaluate((e) => e.lastElementChild?.getAttribute("data-testid")),
    )
    .toBe("tavern-upgrade-card")
  await expect(upgradeCard(page).getByTestId("tavern-level")).toHaveText(
    "Poziom 1 z 3",
  )
  await expect(upgradeCard(page).getByTestId("tavern-slots")).toHaveText(
    "Najemników do wyboru: 2 → 5",
  )
  await expect(
    upgradeCard(page).getByTestId("tavern-upgrade-price"),
  ).toHaveText(/^Cena rozbudowy: 10\s000 złota$/)
  // 1000 złota to za mało
  await expect(page.getByTestId("tavern-upgrade-button")).toBeDisabled()
  await expect(page.getByTestId("tavern-upgrade-blocked")).toHaveText(
    "Za mało złota",
  )
})

test("Rozbuduj: wyższy poziom i od razu nowi najemnicy", async ({
  page,
  request,
}) => {
  const id = await playerId(request)
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: 10_000 },
  })
  const before = await recruitsInApi(request)
  await page.goto("/tavern")
  await expect(page.getByTestId("gold-amount")).toHaveText(/^11\s000$/)

  await page.getByTestId("tavern-upgrade-button").click()

  await expect(page.getByText("Karczma rozbudowana do poziomu 2")).toBeVisible()
  await expect(upgradeCard(page)).toHaveAttribute("data-level", "2")
  await expect(upgradeCard(page).getByTestId("tavern-slots")).toHaveText(
    "Najemników do wyboru: 5 → 8",
  )
  await expect(cards(page)).toHaveCount(5)
  await expect(page.getByTestId("gold-amount")).toHaveText("1000")
  // dotychczasowi najemnicy zostali
  const after = await recruitsInApi(request)
  for (const recruit of before) expect(after).toContain(recruit)
})

test("Najwyższy poziom: bez przycisku rozbudowy", async ({ page, request }) => {
  const id = await playerId(request)
  await request.put(`${API}/admin/game/players/${id}/buildings/tavern`, {
    headers: await adminHeaders(),
    data: { level: 3 },
  })
  await page.goto("/tavern")

  await expect(upgradeCard(page).getByTestId("tavern-level")).toHaveText(
    "Poziom 3 z 3",
  )
  await expect(upgradeCard(page)).toContainText(
    "Karczma jest w pełni rozbudowana.",
  )
  await expect(page.getByTestId("tavern-upgrade-button")).toHaveCount(0)
  await expect(
    upgradeCard(page).getByTestId("tavern-upgrade-price"),
  ).toHaveText("Najwyższy poziom")
})

test("Pusta karczma nadal pokazuje kartę rozbudowy", async ({
  page,
  request,
}) => {
  const id = await playerId(request)
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: 1000 },
  })
  for (const recruit of await recruitsInApi(request)) {
    await request.post(`${API}/game/characters/${recruit}/recruit`, {
      headers: auth(),
    })
  }
  await page.goto("/tavern")

  await expect(page.getByTestId("recruits-empty")).toBeVisible()
  await expect(upgradeCard(page)).toBeVisible()
})
