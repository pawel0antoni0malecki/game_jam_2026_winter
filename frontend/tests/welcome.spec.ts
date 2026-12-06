import { expect, type Page, test } from "@playwright/test"

import { randomEmail, randomPassword } from "./utils/random"
import { logInUser, logOutUser } from "./utils/user"

// Pierwsze logowanie: biała ramka z artefaktem, który gracz dostał na start
// (artefakt miesiąca urodzenia: marzec -> 3 Krwawy Kieł).

test.use({ storageState: { cookies: [], origins: [] } })
const API = `${process.env.VITE_API_URL}/api/v1`

async function newAccount(page: Page, birth_date = "1990-03-14") {
  const email = randomEmail()
  const password = randomPassword()
  await page.request.post(`${API}/users/signup`, {
    data: { email, password, birth_date },
  })
  return { email, password }
}

// w testach powitanie jest domyślnie wyłączone: tu włączone
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    ;(window as unknown as { __forceWelcome: boolean }).__forceWelcome = true
  })
})

const frame = (page: Page) => page.getByTestId("welcome-artifact")

test("Pierwsze logowanie: biała ramka z pierwszym artefaktem", async ({
  page,
}) => {
  const { email, password } = await newAccount(page)
  await logInUser(page, email, password)
  await expect(frame(page)).toBeVisible()
  await expect(frame(page)).toHaveAttribute("data-artifact", "3")
  await expect(frame(page)).toContainText(
    "Na start dostałeś swój pierwszy artefakt",
  )
  await expect(page.getByTestId("welcome-artifact-name")).toHaveText(
    "Krwawy Kieł",
  )
  await expect(frame(page)).toContainText("ekwipunku")
  const border = await frame(page).evaluate(
    (el) => getComputedStyle(el).borderTopColor,
  )
  expect(border).toBe("rgb(255, 255, 255)")
})

test("Ramka zostaje po odświeżeniu; Zamknij ją chowa na dobre", async ({
  page,
}) => {
  const { email, password } = await newAccount(page)
  await logInUser(page, email, password)
  await expect(frame(page)).toBeVisible()
  await page.reload()
  await expect(frame(page)).toBeVisible()
  await page.getByTestId("welcome-close").click()
  await expect(frame(page)).toHaveCount(0)
  await page.reload()
  await expect(page.getByTestId("user-menu")).toBeVisible()
  await page.waitForTimeout(800)
  await expect(frame(page)).toHaveCount(0)
})

test("Do ekwipunku: zamyka ramkę i prowadzi do artefaktu", async ({ page }) => {
  const { email, password } = await newAccount(page, "1990-07-01")
  await logInUser(page, email, password)
  await expect(frame(page)).toHaveAttribute("data-artifact", "7")
  await page.getByTestId("welcome-inventory").click()
  await expect(page).toHaveURL(/\/items$/)
  await expect(frame(page)).toHaveCount(0)
})

test("Escape zamyka ramkę", async ({ page }) => {
  const { email, password } = await newAccount(page)
  await logInUser(page, email, password)
  await expect(frame(page)).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(frame(page)).toHaveCount(0)
})

test("Kolejne logowanie: bez ramki", async ({ page }) => {
  const { email, password } = await newAccount(page)
  await logInUser(page, email, password)
  await page.getByTestId("welcome-close").click()
  await logOutUser(page)
  await logInUser(page, email, password)
  await page.waitForTimeout(800)
  await expect(frame(page)).toHaveCount(0)
})

test.describe("Bez __forceWelcome", () => {
  test("przeglądarka testów nie pokazuje ramki", async ({ browser }) => {
    const context = await browser.newContext({
      storageState: { cookies: [], origins: [] },
    })
    const page = await context.newPage()
    const { email, password } = await newAccount(page)
    await logInUser(page, email, password)
    await page.waitForTimeout(800)
    await expect(frame(page)).toHaveCount(0)
    await context.close()
  })
})
