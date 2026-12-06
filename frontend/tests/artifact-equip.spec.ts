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

// Miejsce na artefakt w dymku bohatera; artefakt z ekwipunku upuszczony na
// bohatera zostaje założony, a noszony wraca do szuflady (zamiana).
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`
let token = ""
const auth = () => ({ Authorization: `Bearer ${token}` })

test.beforeEach(async ({ page, request }) => {
  const email = randomEmail()
  const password = randomPassword()
  await request.post(`${API}/users/signup`, {
    // urodzony w styczniu: Amulet Strażnika Krypt (1, obrona +8) w szufladzie 0
    data: { email, password, birth_date: "1990-01-01" },
  })
  await logInUser(page, email, password)
  token =
    (await page.evaluate(() => localStorage.getItem("access_token"))) ?? ""
})

const drag = async (page: Page, from: Locator, to: Locator) => {
  // profil gry, ekwipunek i pasek bohaterów wczytują się po zalogowaniu:
  // czekamy na oba elementy, zanim zmierzymy ich położenie
  await expect(from).toBeVisible()
  await expect(to).toBeVisible()
  if ((await from.getAttribute("data-testid"))?.startsWith("hotspot-"))
    await expect(from).toHaveAttribute("data-artifact", /\d+/)
  const a = await from.boundingBox()
  const b = await to.boundingBox()
  if (!a || !b) throw new Error("brak źródła albo celu")
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2)
  await page.mouse.down()
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 8 })
  await page.mouse.up()
}

const firstHero = (page: Page) =>
  page.getByTestId("hero-bar").getByTestId("hero").first()
const cell = (page: Page, i: number) => page.getByTestId(`hotspot-${i}`)

async function heroArtifactInApi(request: APIRequestContext, heroId: string) {
  const d = await (
    await request.get(`${API}/game/characters/${heroId}`, { headers: auth() })
  ).json()
  return d.character.artifact_id
}

async function artifactsInApi(request: APIRequestContext) {
  return (await (
    await request.get(`${API}/game/artifacts`, { headers: auth() })
  ).json()) as {
    artifact: { id: number; x: number | null; y: number | null }
    definition: { id: number }
    character_id: number | null
  }[]
}

/** Daje artefakt (definicja) i kładzie go w szufladzie. */
async function grantArtifact(
  request: APIRequestContext,
  definition: number,
  at: number,
) {
  let playerId = 0
  await expect
    .poll(async () => {
      const r = await request.get(`${API}/game/player`, { headers: auth() })
      playerId = r.ok() ? (await r.json()).id : 0
      return playerId
    })
    .toBeGreaterThan(0)
  const r = await request.post(
    `${API}/admin/game/players/${playerId}/artifacts`,
    {
      headers: await adminHeaders(),
      data: { definition_id: definition, count: 1 },
    },
  )
  const [id] = (await r.json()).value
  await request.put(`${API}/game/artifacts/${id}/position`, {
    headers: auth(),
    data: { x: at % 6, y: Math.floor(at / 6) },
  })
  return id as number
}

test("Dymek bohatera ma puste miejsce na artefakt", async ({ page }) => {
  await page.goto("/items")
  await firstHero(page).hover()

  const slot = page.getByTestId("hero-artifact-slot")
  await expect(slot).toBeVisible()
  await expect(slot).not.toHaveAttribute("data-artifact")
  await expect(page.getByTestId("hero-artifact")).toHaveText("brak")
  await expect(page.getByTestId("hero-stats")).toContainText(
    "Przeciągnij artefakt z ekwipunku na bohatera",
  )
})

test("Artefakt upuszczony na bohatera wskakuje w jego miejsce", async ({
  page,
  request,
}) => {
  await page.goto("/items")
  await expect(cell(page, 0)).toHaveAttribute("data-artifact", "1")
  const heroId = (await firstHero(page).getAttribute("data-hero")) ?? ""

  await drag(page, cell(page, 0), firstHero(page))

  // szuflada od razu pusta, artefakt nie został usunięty
  await expect(cell(page, 0)).not.toHaveAttribute("data-artifact", {
    timeout: 150,
  })
  await firstHero(page).hover()
  await expect(page.getByTestId("hero-artifact-slot")).toHaveAttribute(
    "data-artifact",
    "1",
  )
  await expect(page.getByTestId("hero-artifact")).toHaveText(
    "Amulet Strażnika Krypt",
  )
  await expect.poll(() => heroArtifactInApi(request, heroId)).not.toBeNull()
  const list = await artifactsInApi(request)
  expect(list).toHaveLength(1)
  expect(list[0].character_id).toBe(Number(heroId))
  // po odświeżeniu nadal założony
  await page.reload()
  await expect(cell(page, 0)).not.toHaveAttribute("data-artifact")
  await firstHero(page).hover()
  await expect(page.getByTestId("hero-artifact-slot")).toHaveAttribute(
    "data-artifact",
    "1",
  )
})

test("Bohater z artefaktem: zamiana, stary wraca do szuflady", async ({
  page,
  request,
}) => {
  await grantArtifact(request, 7, 10) // Kamień Szybkości w szufladzie 10
  await page.goto("/items")
  await expect(cell(page, 10)).toHaveAttribute("data-artifact", "7")
  const heroId = (await firstHero(page).getAttribute("data-hero")) ?? ""
  await drag(page, cell(page, 0), firstHero(page)) // amulet na bohatera
  await expect(cell(page, 0)).not.toHaveAttribute("data-artifact")

  await drag(page, cell(page, 10), firstHero(page)) // kamień na bohatera

  // amulet od razu w szufladzie kamienia
  await expect(cell(page, 10)).toHaveAttribute("data-artifact", "1", {
    timeout: 150,
  })
  await firstHero(page).hover()
  await expect(page.getByTestId("hero-artifact-slot")).toHaveAttribute(
    "data-artifact",
    "7",
  )
  await expect
    .poll(async () => {
      const list = await artifactsInApi(request)
      const amulet = list.find((a) => a.definition.id === 1)
      const stone = list.find((a) => a.definition.id === 7)
      return [amulet?.artifact.x, amulet?.artifact.y, stone?.character_id]
    })
    .toEqual([4, 1, Number(heroId)])
  await page.reload()
  await expect(cell(page, 10)).toHaveAttribute("data-artifact", "1")
})

test("Założony artefakt podnosi obronę w dymku", async ({ page, request }) => {
  await page.goto("/items")
  const heroId = (await firstHero(page).getAttribute("data-hero")) ?? ""
  const before = await (
    await request.get(`${API}/game/characters/${heroId}/combat-stats`, {
      headers: auth(),
    })
  ).json()

  await drag(page, cell(page, 0), firstHero(page))
  await expect.poll(() => heroArtifactInApi(request, heroId)).not.toBeNull()

  await firstHero(page).hover()
  await expect(page.getByTestId("hero-stats")).toContainText(
    `Obrona${before.defense + 8}/75`,
  )
})

test("Artefakt na bohatera na arenie też się zakłada", async ({
  page,
  request,
}) => {
  // bohater na polu areny, artefakt z ekwipunku: przeciąganie w obrębie
  // jednej strony, więc bohater z paska na ekranie ekwipunku
  await page.goto("/items")
  const heroes = page.getByTestId("hero-bar").getByTestId("hero")
  await expect(heroes).toHaveCount(2)
  const second = (await heroes.nth(1).getAttribute("data-hero")) ?? ""
  // artefakt wczytany do pierwszej przegródki, zanim go chwycimy
  await expect(cell(page, 0)).toHaveAttribute("data-artifact", /\d+/)

  await drag(page, cell(page, 0), heroes.nth(1))

  await expect.poll(() => heroArtifactInApi(request, second)).not.toBeNull()
  const first = (await heroes.nth(0).getAttribute("data-hero")) ?? ""
  expect(await heroArtifactInApi(request, first)).toBeNull()
})
