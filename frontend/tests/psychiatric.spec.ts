import { type APIRequestContext, expect, test } from "@playwright/test"

import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Psychiatryk: 3 miejsca na drzwiach cel. Na start gracz ma 1 odblokowane, 2 są
// zablokowane z ceną odblokowania; pod każdym miejscem jest cena leczenia
// psychiki. Odblokowanie psychiatryka nie zmienia lecznicy (i odwrotnie).
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`
let token = ""

// nowe konto; profil gry zakłada strona po zalogowaniu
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

const playerId = async (request: APIRequestContext) => {
  let id = 0
  await expect
    .poll(async () => {
      const r = await request.get(`${API}/game/player`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      id = r.ok() ? (await r.json()).id : 0
      return id
    })
    .toBeGreaterThan(0)
  return id
}

test("Trzy miejsca: pierwsze wolne, dwa zablokowane", async ({ page }) => {
  await page.goto("/psychiatric")

  await expect(page.getByTestId("cell-0")).toContainText("Wolna cela")
  await expect(page.getByTestId("cell-0")).not.toHaveAttribute("data-locked")
  for (const i of [1, 2]) {
    await expect(page.getByTestId(`cell-${i}`)).toHaveAttribute(
      "data-locked",
      "true",
    )
  }
})

test("Zablokowane miejsca podają cenę odblokowania", async ({ page }) => {
  await page.goto("/psychiatric")

  await expect(page.getByTestId("cell-1")).toContainText(
    "Zapłać 7500 złota, aby odblokować to miejsce",
  )
  // 15 000 z twardą spacją (zapis polski)
  await expect(page.getByTestId("cell-2")).toContainText(/Zapłać 15\s000 złota/)
})

test("Odblokować można tylko kolejne miejsce", async ({ page }) => {
  await page.goto("/psychiatric")

  await expect(
    page.getByTestId("cell-1").getByRole("button", { name: "Odblokuj" }),
  ).toBeVisible()
  await expect(page.getByTestId("cell-2").getByRole("button")).toHaveCount(0)
  await expect(page.getByTestId("cell-2")).toContainText(
    "Najpierw odblokuj poprzednie miejsce",
  )
})

test("Pod każdym miejscem jest cena leczenia", async ({ page }) => {
  await page.goto("/psychiatric")

  for (const i of [0, 1, 2]) {
    const price = page.getByTestId(`cell-price-${i}`)
    await expect(price).toContainText("Cena leczenia")
    await expect(price).toHaveText("Cena leczenia: 800 złota")
    // psychiatryk leczy tylko psychikę: bez zdrowia
    await expect(price).not.toContainText("zdrowi")
    // napis leży pod ramką
    const cell = await page.getByTestId(`cell-${i}`).boundingBox()
    const label = await price.boundingBox()
    expect(label?.y ?? 0).toBeGreaterThanOrEqual(
      (cell?.y ?? 0) + (cell?.height ?? 0),
    )
  }
})

test("Za mało złota: komunikat i miejsce zostaje zablokowane", async ({
  page,
}) => {
  await page.goto("/psychiatric")

  await page.getByRole("button", { name: "Odblokuj" }).click()

  await expect(page.getByText(/złota/i).first()).toBeVisible()
  await expect(page.getByTestId("cell-1")).toHaveAttribute(
    "data-locked",
    "true",
  )
})

test("Odblokowanie za złoto: miejsce staje się wolne", async ({
  page,
  request,
}) => {
  const id = await playerId(request)
  await request.post(`${API}/admin/game/players/${id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: 7500 },
  })
  await page.goto("/psychiatric")

  await page.getByRole("button", { name: "Odblokuj" }).click()

  await expect(page.getByTestId("cell-1")).toContainText("Wolna cela")
  await expect(page.getByTestId("cell-1")).not.toHaveAttribute("data-locked")
  // teraz można odblokować trzecie
  await expect(
    page.getByTestId("cell-2").getByRole("button", { name: "Odblokuj" }),
  ).toBeVisible()
  const player = await (
    await request.get(`${API}/game/player`, {
      headers: { Authorization: `Bearer ${token}` },
    })
  ).json()
  expect(player.psychiatric_capacity).toBe(2)
  expect(player.infirmary_capacity).toBe(1)
  expect(player.gold).toBe(1000)
})
