import { expect, test } from "@playwright/test"

import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Gdy zginą wszyscy bohaterowie gracza, serwer dodaje dwóch nowych,
// losowych, a gra pokazuje o tym białą ramkę: zawsze jest czym grać.
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`

test("Śmierć całej drużyny: dwóch nowych bohaterów i powiadomienie", async ({
  page,
  request,
}) => {
  const email = randomEmail()
  const password = randomPassword()
  await request.post(`${API}/users/signup`, {
    data: { email, password, birth_date: "1990-01-01" },
  })
  await logInUser(page, email, password)
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  const headers = { Authorization: `Bearer ${token}` }
  let heroes: { id: number; name: string }[] = []
  await expect
    .poll(async () => {
      const r = await request.get(`${API}/game/lists/active`, { headers })
      heroes = r.ok() ? await r.json() : []
      return heroes.length
    })
    .toBe(2)
  await page.goto("/items")
  await expect(page.getByTestId("hero-bar").getByTestId("hero")).toHaveCount(2)

  const admin = await adminHeaders()
  // pierwszy ginie: drugi zostaje, bez powiadomienia
  await request.post(`${API}/admin/game/characters/${heroes[0].id}/kill`, {
    headers: admin,
  })
  await page.waitForTimeout(3500)
  await expect(page.getByTestId("player-notice")).toHaveCount(0)

  // ostatni ginie: powiadomienie (odświeżane co 3 s, bez przeładowania)
  await request.post(`${API}/admin/game/characters/${heroes[1].id}/kill`, {
    headers: admin,
  })
  const notice = page.getByTestId("player-notice")
  await expect(notice).toBeVisible({ timeout: 6000 })
  await expect(notice).toHaveAttribute("data-kind", "new_heroes")
  const border = await notice.evaluate(
    (e) => getComputedStyle(e).borderTopColor,
  )
  expect(border).toBe("rgb(255, 255, 255)")

  const fresh: { id: number; name: string }[] = await (
    await request.get(`${API}/game/lists/active`, { headers })
  ).json()
  expect(fresh).toHaveLength(2)
  const text = page.getByTestId("player-notice-text")
  await expect(text).toContainText("Wszyscy twoi bohaterowie polegli")
  for (const h of fresh) {
    expect(heroes.map((x) => x.id)).not.toContain(h.id)
    await expect(text).toContainText(h.name)
  }

  await page.getByTestId("player-notice-close").click()
  await expect(notice).toHaveCount(0)
  // nowi bohaterowie od razu na pasku
  await expect(page.getByTestId("hero-bar").getByTestId("hero")).toHaveCount(2)
  await page.reload()
  await expect(page.getByTestId("hero-bar").getByTestId("hero")).toHaveCount(2)
  await page.waitForTimeout(3500)
  await expect(notice).toHaveCount(0)
})
