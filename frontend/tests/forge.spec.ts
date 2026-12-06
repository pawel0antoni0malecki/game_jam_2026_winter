import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"

import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Kuźnia: pole na bohatera (kowadło), z lewej ramka ulepszania broni,
// z prawej ramka ulepszania pancerza.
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

const addGold = async (request: APIRequestContext, amount: number) =>
  request.post(`${API}/admin/game/players/${await playerId(request)}/gold`, {
    headers: await adminHeaders(),
    data: { amount },
  })

const character = async (request: APIRequestContext, id: string) =>
  (
    await (
      await request.get(`${API}/game/characters/${id}`, { headers: auth() })
    ).json()
  ).character

const bar = (page: Page) => page.getByTestId("hero-bar").getByTestId("hero")
const slot = (page: Page) => page.getByTestId("forge-slot")

async function drag(
  page: Page,
  from: { x: number; y: number },
  to: { x: number; y: number },
) {
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(to.x, to.y, { steps: 10 })
  await page.mouse.up()
}

const center = async (locator: ReturnType<Page["locator"]>) => {
  const b = await locator.boundingBox()
  if (!b) throw new Error("brak elementu")
  return { x: b.x + b.width / 2, y: b.y + b.height / 2 }
}

/** Kładzie i-tego bohatera z paska na kowadle; zwraca jego id. */
async function putOnAnvil(page: Page, index = 0) {
  const hero = bar(page).nth(index)
  const id = (await hero.getAttribute("data-hero")) ?? ""
  await drag(page, await center(hero), await center(slot(page)))
  await expect(slot(page).getByTestId("hero")).toHaveAttribute("data-hero", id)
  return id
}

async function openForge(page: Page, request: APIRequestContext) {
  await playerId(request)
  await page.goto("/blacksmith")
  await expect(bar(page)).toHaveCount(2)
}

test("Kuźnia: ramka broni z lewej, pole na bohatera, ramka pancerza z prawej", async ({
  page,
  request,
}) => {
  await openForge(page, request)
  const weapon = await page.getByTestId("forge-weapon").boundingBox()
  const anvil = await slot(page).boundingBox()
  const armor = await page.getByTestId("forge-armor").boundingBox()
  if (!weapon || !anvil || !armor) throw new Error("brak miejsc")
  expect(weapon.x + weapon.width).toBeLessThan(anvil.x)
  expect(anvil.x + anvil.width).toBeLessThan(armor.x)
  await expect(page.getByTestId("forge-weapon")).toContainText("Broń")
  await expect(page.getByTestId("forge-armor")).toContainText("Pancerz")
  await expect(slot(page)).toHaveText("Połóż bohatera")
  // bez bohatera: podpowiedź, bez przycisków
  await expect(page.getByTestId("forge-weapon-empty")).toBeVisible()
  await expect(page.getByTestId("forge-armor-empty")).toBeVisible()
  await expect(page.getByRole("button", { name: "Ulepsz" })).toHaveCount(0)
})

test("Bohater położony na kowadle: ramki pokazują jego broń i pancerz", async ({
  page,
  request,
}) => {
  await openForge(page, request)
  const id = await putOnAnvil(page)

  // zniknął z paska, ale nadal jest w drużynie
  await expect(bar(page)).toHaveCount(1)
  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 2/16")
  const name = (await character(request, id)).name
  for (const part of ["weapon", "armor"]) {
    await expect(page.getByTestId(`forge-${part}`)).toContainText(name)
    await expect(page.getByTestId(`forge-${part}-level`)).toHaveText(
      "Poziom 1 z 3",
    )
    await expect(page.getByTestId(`forge-${part}-price`)).toHaveText(
      "Cena: 2500 złota",
    )
  }
  await expect(page.getByTestId("forge-weapon-bonus")).toHaveText(
    "+0% obrażeń → +15% obrażeń",
  )
  await expect(page.getByTestId("forge-armor-bonus")).toHaveText(
    "+0 obrony → +5 obrony",
  )
  // 1000 złota: za mało
  await expect(page.getByTestId("forge-weapon-button")).toBeDisabled()
  await expect(page.getByTestId("forge-weapon-blocked")).toHaveText(
    "Za mało złota",
  )
})

test("Ulepsz broń, potem pancerz: poziomy rosną, złoto maleje", async ({
  page,
  request,
}) => {
  await addGold(request, 4000) // razem 5000
  await openForge(page, request)
  const id = await putOnAnvil(page)

  await page.getByTestId("forge-weapon-button").click()
  await expect(page.getByTestId("forge-weapon-level")).toHaveText(
    "Poziom 2 z 3",
  )
  await expect(page.getByTestId("forge-weapon-price")).toHaveText(
    "Cena: 4000 złota",
  )
  await expect(page.getByTestId("gold-amount")).toHaveText("2500")

  await page.getByTestId("forge-armor-button").click()
  await expect(page.getByTestId("forge-armor-level")).toHaveText("Poziom 2 z 3")
  await expect(page.getByTestId("gold-amount")).toHaveText("0")
  const hero = await character(request, id)
  expect([hero.weapon_level, hero.armor_level]).toEqual([2, 2])
  // na serwerze też 0 złota
  const player = await (
    await request.get(`${API}/game/player`, { headers: auth() })
  ).json()
  expect(player.gold).toBe(0)
})

test("Najwyższy poziom: bez przycisku", async ({ page, request }) => {
  await openForge(page, request)
  const id = (await bar(page).first().getAttribute("data-hero")) ?? ""
  await request.patch(`${API}/admin/game/characters/${id}`, {
    headers: await adminHeaders(),
    data: { weapon_level: 3 },
  })
  await page.reload()
  await expect(bar(page)).toHaveCount(2)
  await putOnAnvil(page)

  await expect(page.getByTestId("forge-weapon-level")).toHaveText(
    "Poziom 3 z 3",
  )
  await expect(page.getByTestId("forge-weapon-price")).toHaveText(
    "Najwyższy poziom",
  )
  await expect(page.getByTestId("forge-weapon-button")).toHaveCount(0)
  await expect(page.getByTestId("forge-weapon-bonus")).toHaveText(
    "+30% obrażeń",
  )
  await expect(page.getByTestId("forge-armor-button")).toBeVisible()
})

test("Inny bohater na zajęte kowadło: poprzedni wraca na pasek", async ({
  page,
  request,
}) => {
  await openForge(page, request)
  const first = await putOnAnvil(page, 0)
  const second = await putOnAnvil(page, 0) // pierwszy z paska to teraz drugi

  expect(second).not.toBe(first)
  await expect(bar(page)).toHaveCount(1)
  await expect(bar(page).first()).toHaveAttribute("data-hero", first)
})

test("Zdjęty z kowadła albo po wyjściu z kuźni: wraca na pasek", async ({
  page,
  request,
}) => {
  await openForge(page, request)
  await putOnAnvil(page)
  // poza pole: na środek grafiki nad kowadłem
  const anvil = await slot(page).boundingBox()
  if (!anvil) throw new Error("brak pola")
  await drag(page, await center(slot(page).getByTestId("hero")), {
    x: anvil.x + anvil.width / 2,
    y: anvil.y - 100,
  })
  await expect(slot(page)).toHaveText("Połóż bohatera")
  await expect(bar(page)).toHaveCount(2)

  await putOnAnvil(page)
  await page.getByRole("link", { name: "Karczma" }).first().click()
  await expect(page).toHaveURL(/\/tavern$/)
  await expect(bar(page)).toHaveCount(2)
  await page.getByRole("link", { name: "Kowal" }).first().click()
  await expect(slot(page)).toHaveText("Połóż bohatera")
})

test("Podczas wyprawy kowal nie pracuje", async ({ page, request }) => {
  await addGold(request, 5000)
  await openForge(page, request)
  // drugi bohater na wyprawę, pierwszy na kowadło
  const away = (await bar(page).nth(1).getAttribute("data-hero")) ?? ""
  await request.post(`${API}/game/characters/${away}/move`, {
    headers: auth(),
    data: { target_list: "expedition", position: 1 },
  })
  const started = await request.post(`${API}/game/expedition/start`, {
    headers: auth(),
    data: { state: {} },
  })
  expect(started.ok()).toBe(true)
  await page.reload()
  await expect(bar(page)).toHaveCount(1)
  await putOnAnvil(page)

  await expect(page.getByTestId("forge-weapon-button")).toBeDisabled()
  await expect(page.getByTestId("forge-weapon-blocked")).toHaveText(
    "Podczas wyprawy kowal nie pracuje",
  )
})

test("Dymek bohatera bez ostrzeżeń Reacta", async ({ page, request }) => {
  const warnings: string[] = []
  page.on("console", (m) => {
    if (m.text().includes("controlled")) warnings.push(m.text())
  })
  await openForge(page, request)
  for (let i = 0; i < 3; i++) {
    await bar(page).first().hover()
    await expect(page.getByRole("tooltip")).toBeVisible()
    // kilka ruchów myszy poza bohatera (Radix zamyka dymek po wyjściu
    // z obszaru między bohaterem a dymkiem)
    // poza bohatera (otwieranie i zamykanie dymka to właśnie zmiana,
    // przy której React ostrzegał)
    await page.mouse.move(600, 300, { steps: 5 })
  }
  await putOnAnvil(page)
  expect(warnings).toEqual([])
})
