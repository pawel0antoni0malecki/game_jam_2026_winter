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

// Szybkie, kolejne przeciągnięcia bez czekania na serwer (jak gracz, który
// przekłada kilka rzeczy pod rząd): nic nie może mrugać w starym miejscu,
// znikać ani skończyć w złym miejscu.
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`
let token = ""
const auth = () => ({ Authorization: `Bearer ${token}` })

test.beforeEach(async ({ page, request }) => {
  const email = randomEmail()
  const password = randomPassword()
  await request.post(`${API}/users/signup`, {
    // urodzony w styczniu: Amulet Strażnika Krypt (1) na polu (0, 0)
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

/** Przeciągnięcie bez żadnego czekania po upuszczeniu. */
const drag = async (page: Page, from: Locator, to: Locator) => {
  const a = await from.boundingBox()
  const b = await to.boundingBox()
  if (!a || !b) throw new Error("brak źródła albo celu")
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2)
  await page.mouse.down()
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 6 })
  await page.mouse.up()
}

/** Licznik zakończonych ruchów (zapytań innych niż GET) wysłanych przez grę. */
function countMoves(page: Page) {
  const done = { count: 0 }
  page.on("requestfinished", (r) => {
    if (r.method() !== "GET" && r.url().includes("/game/")) done.count++
  })
  return done
}

// zaraz po upuszczeniu (bez czekania na serwer)
const NOW = { timeout: 150 }

// --- bohaterowie ------------------------------------------------------------------

const barHeroes = (page: Page) =>
  page.getByTestId("hero-bar").getByTestId("hero")
const slot = (page: Page, i: number) => page.getByTestId(`arena-slot-${i}`)

/** Miejsca drużyny wyprawy w API: id bohatera -> miejsce 1-4. */
async function partyInApi(request: APIRequestContext) {
  const heroes = await (
    await request.get(`${API}/game/lists/expedition`, { headers: auth() })
  ).json()
  const places: Record<string, number> = {}
  for (const h of heroes) {
    const d = await (
      await request.get(`${API}/game/characters/${h.id}`, { headers: auth() })
    ).json()
    places[h.id] = d.position
  }
  return places
}

test("Bohater od razu na polu po upuszczeniu (bez mrugania na pasku)", async ({
  page,
}) => {
  await page.goto("/arena")
  await expect(barHeroes(page)).toHaveCount(2)
  const id = (await barHeroes(page).first().getAttribute("data-hero")) ?? ""

  await drag(page, barHeroes(page).first(), slot(page, 1))

  await expect(slot(page, 1)).toHaveAttribute("data-hero", id, NOW)
  await expect(barHeroes(page)).toHaveCount(1, NOW)
  // i nie wraca na chwilę na pasek, gdy przychodzi odpowiedź serwera
  for (let i = 0; i < 10; i++) {
    expect(await barHeroes(page).count()).toBe(1)
    await page.waitForTimeout(50)
  }
})

test("Kilka szybkich przeciągnięć bohaterów pod rząd", async ({
  page,
  request,
}) => {
  await page.goto("/arena")
  await expect(barHeroes(page)).toHaveCount(2)
  const moves = countMoves(page)
  const a = (await barHeroes(page).nth(0).getAttribute("data-hero")) ?? ""
  const b = (await barHeroes(page).nth(1).getAttribute("data-hero")) ?? ""

  // po każdym upuszczeniu zmiana widoczna od razu (gracz widzi ją przed
  // następnym ruchem), a serwer dostaje ruchy w kolejce
  await drag(page, barHeroes(page).first(), slot(page, 0)) // a -> pole 1
  await expect(slot(page, 0)).toHaveAttribute("data-hero", a, NOW)
  await drag(page, barHeroes(page).first(), slot(page, 1)) // b -> pole 2
  await expect(slot(page, 1)).toHaveAttribute("data-hero", b, NOW)
  await drag(page, slot(page, 0).getByTestId("hero"), slot(page, 3)) // a -> 4
  await expect(slot(page, 3)).toHaveAttribute("data-hero", a, NOW)
  await drag(page, slot(page, 1).getByTestId("hero"), slot(page, 3)) // zamiana

  await expect(slot(page, 3)).toHaveAttribute("data-hero", b)
  await expect(slot(page, 1)).toHaveAttribute("data-hero", a)
  await expect(barHeroes(page)).toHaveCount(0)
  await expect.poll(() => moves.count).toBe(4) // cała kolejka ruchów
  await expect.poll(() => partyInApi(request)).toEqual({ [a]: 2, [b]: 4 })
  await page.reload()
  await expect(slot(page, 3)).toHaveAttribute("data-hero", b)
  await expect(slot(page, 1)).toHaveAttribute("data-hero", a)
})

test("Szybko tam i z powrotem: bohater kończy na pasku", async ({
  page,
  request,
}) => {
  await page.goto("/arena")
  await expect(barHeroes(page)).toHaveCount(2)
  const moves = countMoves(page)

  for (let i = 0; i < 3; i++) {
    await drag(page, barHeroes(page).first(), slot(page, 2))
    await expect(slot(page, 2).getByTestId("hero")).toBeVisible(NOW)
    await drag(
      page,
      slot(page, 2).getByTestId("hero"),
      page.getByTestId("hero-count"),
    )
    await expect(barHeroes(page)).toHaveCount(2, NOW)
  }

  // wszystkie 6 ruchów z kolejki doszło do serwera
  await expect.poll(() => moves.count).toBe(6)
  expect(await partyInApi(request)).toEqual({})
  await page.reload()
  await expect(barHeroes(page)).toHaveCount(2)
})

test("Szybko do lecznicy i z powrotem", async ({ page, request }) => {
  await page.goto("/infirmary")
  await expect(barHeroes(page)).toHaveCount(2)
  const moves = countMoves(page)

  await drag(page, barHeroes(page).first(), page.getByTestId("bed-0"))
  await expect(page.getByTestId("bed-0").getByTestId("hero")).toBeVisible(NOW)
  await drag(
    page,
    page.getByTestId("bed-0").getByTestId("hero"),
    page.getByTestId("hero-count"),
  )
  await expect(barHeroes(page)).toHaveCount(2, NOW)
  const last = Number(await barHeroes(page).last().getAttribute("data-hero"))
  await drag(page, barHeroes(page).last(), page.getByTestId("bed-0"))
  await expect(page.getByTestId("bed-0")).toHaveAttribute(
    "data-hero",
    String(last),
    NOW,
  )

  await expect.poll(() => moves.count).toBe(3) // cała kolejka ruchów
  await expect
    .poll(async () =>
      (
        await (
          await request.get(`${API}/game/lists/infirmary`, {
            headers: auth(),
          })
        ).json()
      ).map((h: { id: number }) => h.id),
    )
    .toEqual([last]) // stan końcowy dopiero po całej kolejce ruchów
  await page.reload()
  await expect(page.getByTestId("bed-0").getByTestId("hero")).toBeVisible()
  await expect(barHeroes(page)).toHaveCount(1)
})

test("Przytrzymanie bez ruchu i puszczenie nie zostawia ducha", async ({
  page,
}) => {
  await page.goto("/arena")
  const hero = barHeroes(page).first()
  const box = await hero.boundingBox()
  if (!box) throw new Error("brak bohatera")
  await page.mouse.move(box.x + 20, box.y + 20)
  await page.mouse.down()
  await page.mouse.move(box.x + 200, box.y - 300, { steps: 5 })
  // puszczenie poza oknem przeglądarki
  await page.mouse.move(-50, -50)
  await page.mouse.up()

  await expect(page.getByTestId("hero-ghost")).toHaveCount(0)
  await expect(barHeroes(page)).toHaveCount(2)
})

// --- artefakty -------------------------------------------------------------------

const cell = (page: Page, i: number) => page.getByTestId(`hotspot-${i}`)

/** Daje artefakty i kładzie je na polach (indeks przegródki, 6 w rzędzie). */
async function grantArtifacts(
  request: APIRequestContext,
  artifacts: { definition: number; cell: number }[],
) {
  const id = await playerId(request)
  const headers = await adminHeaders()
  for (const { definition, cell } of artifacts) {
    const r = await request.post(`${API}/admin/game/players/${id}/artifacts`, {
      headers,
      data: { definition_id: definition, count: 1 },
    })
    expect(r.ok()).toBe(true)
    const [artifactId] = (await r.json()).value
    const placed = await request.put(
      `${API}/game/artifacts/${artifactId}/position`,
      { headers: auth(), data: { x: cell % 6, y: Math.floor(cell / 6) } },
    )
    expect(placed.ok()).toBe(true)
  }
}

/** Artefakty w API: numer definicji -> pole (indeks przegródki). */
async function shelfInApi(request: APIRequestContext) {
  const list = await (
    await request.get(`${API}/game/artifacts`, { headers: auth() })
  ).json()
  const shelf: Record<number, number> = {}
  for (const a of list) shelf[a.definition.id] = a.artifact.y * 6 + a.artifact.x
  return shelf
}

/** Indeks przegródki z artefaktem o danej definicji. */
const cellOf = (page: Page, definition: number) =>
  page.locator(`[data-artifact="${definition}"]`)

test("Kilka szybkich przeciągnięć artefaktów pod rząd", async ({
  page,
  request,
}) => {
  await grantArtifacts(request, [
    { definition: 7, cell: 1 },
    { definition: 9, cell: 2 },
  ])
  await page.goto("/items")
  await expect(page.locator("[data-artifact]")).toHaveCount(3)
  const moves = countMoves(page)

  await drag(page, cellOf(page, 1), cell(page, 20)) // amulet -> 20
  await expect(cell(page, 20)).toHaveAttribute("data-artifact", "1", NOW)
  await drag(page, cellOf(page, 7), cell(page, 21)) // 7 -> 21
  await expect(cell(page, 21)).toHaveAttribute("data-artifact", "7", NOW)
  await drag(page, cell(page, 20), cell(page, 21)) // zamiana 1 <-> 7
  await expect(cell(page, 21)).toHaveAttribute("data-artifact", "1", NOW)
  await drag(page, cellOf(page, 9), cell(page, 20)) // 9 na zajęte 20: zamiana z 7
  await expect(cell(page, 20)).toHaveAttribute("data-artifact", "9", NOW)

  const expected = { 1: 21, 9: 20 } as Record<number, number>
  await expect.poll(() => moves.count).toBe(4) // cała kolejka ruchów
  await expect
    .poll(async () => {
      const s = await shelfInApi(request)
      return [s[1], s[9]]
    })
    .toEqual([expected[1], expected[9]])
  // artefakt 7 dostał stare pole artefaktu 9, nic nie zniknęło
  const api = await shelfInApi(request)
  expect(Object.keys(api)).toHaveLength(3)
  await page.reload()
  await expect(cell(page, 21)).toHaveAttribute("data-artifact", "1")
  await expect(cell(page, 20)).toHaveAttribute("data-artifact", "9")
  await expect(cell(page, api[7])).toHaveAttribute("data-artifact", "7")
})

test("Artefakt nie mruga w starym miejscu po upuszczeniu", async ({ page }) => {
  await page.goto("/items")
  await expect(cell(page, 0)).toHaveAttribute("data-artifact", "1")

  await drag(page, cell(page, 0), cell(page, 13))

  await expect(cell(page, 13)).toHaveAttribute("data-artifact", "1", NOW)
  for (let i = 0; i < 12; i++) {
    expect(await cell(page, 13).getAttribute("data-artifact")).toBe("1")
    expect(await cell(page, 0).getAttribute("data-artifact")).toBeNull()
    await page.waitForTimeout(40)
  }
})
