import { expect, type Page, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { createUser } from "./utils/privateApi.ts"
import { randomEmail, randomPassword } from "./utils/random.ts"

// Testy logowania przez frontend: prawdziwa przeglądarka, frontend i backend.
test.use({ storageState: { cookies: [], origins: [] } })

const fillForm = async (page: Page, email: string, password: string) => {
  await page.getByTestId("email-input").fill(email)
  await page.getByTestId("password-input").fill(password)
}

const submit = (page: Page) =>
  page.getByRole("button", { name: "Zaloguj", exact: true }).click()

const token = (page: Page) =>
  page.evaluate(() => localStorage.getItem("access_token"))

const logIn = async (page: Page, email: string, password: string) => {
  await page.goto("/login")
  await fillForm(page, email, password)
  await submit(page)
  await page.waitForURL("/")
}

test("Pola są widoczne, puste i edytowalne", async ({ page }) => {
  await page.goto("/login")

  for (const id of ["email-input", "password-input"]) {
    const input = page.getByTestId(id)
    await expect(input).toBeVisible()
    await expect(input).toHaveValue("")
    await expect(input).toBeEditable()
  }
})

test("Widać nagłówek, przycisk Zaloguj i link do rejestracji", async ({
  page,
}) => {
  await page.goto("/login")

  await expect(page.getByRole("heading", { name: "Zaloguj się" })).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Zaloguj", exact: true }),
  ).toBeVisible()
  await expect(
    page.getByRole("link", { name: "Zarejestruj się" }),
  ).toBeVisible()
})

test("Link do rejestracji prowadzi na /signup", async ({ page }) => {
  await page.goto("/login")

  await page.getByRole("link", { name: "Zarejestruj się" }).click()

  await expect(page).toHaveURL("/signup")
  await expect(page.getByRole("heading", { name: "Rejestracja" })).toBeVisible()
})

test("Logowanie poprawnym e-mailem i hasłem", async ({ page }) => {
  await logIn(page, firstSuperuser, firstSuperuserPassword)

  await expect(page).toHaveURL("/")
  expect(await token(page)).toBeTruthy()
})

test("Logowanie świeżo utworzonego użytkownika", async ({ page }) => {
  const email = randomEmail()
  const password = randomPassword()
  await createUser({ email, password })

  await logIn(page, email, password)

  expect(await token(page)).toBeTruthy()
})

test("Logowanie z wciśnięciem Enter w polu hasła", async ({ page }) => {
  await page.goto("/login")
  await fillForm(page, firstSuperuser, firstSuperuserPassword)

  await page.getByTestId("password-input").press("Enter")

  await page.waitForURL("/")
  expect(await token(page)).toBeTruthy()
})

test("Błędne hasło: zostajemy na /login bez tokena", async ({ page }) => {
  await page.goto("/login")
  await fillForm(page, firstSuperuser, randomPassword())
  await submit(page)

  await expect(page.getByText("Incorrect email or password")).toBeVisible()
  await expect(page).toHaveURL("/login")
  expect(await token(page)).toBeNull()
})

test("Nieistniejący użytkownik: błąd logowania", async ({ page }) => {
  await page.goto("/login")
  await fillForm(page, randomEmail(), randomPassword())
  await submit(page)

  await expect(page.getByText("Incorrect email or password")).toBeVisible()
  expect(await token(page)).toBeNull()
})

test("Niepoprawny e-mail: komunikat formularza", async ({ page }) => {
  await page.goto("/login")
  await fillForm(page, "to-nie-email", firstSuperuserPassword)
  await submit(page)

  await expect(page.getByText("Podaj poprawny adres e-mail")).toBeVisible()
  await expect(page).toHaveURL("/login")
})

test("Puste pola: komunikaty formularza", async ({ page }) => {
  await page.goto("/login")
  await submit(page)

  await expect(page.getByText("Podaj poprawny adres e-mail")).toBeVisible()
  await expect(page.getByText("Podaj hasło")).toBeVisible()
  expect(await token(page)).toBeNull()
})

test("Za krótkie hasło: komunikat formularza", async ({ page }) => {
  await page.goto("/login")
  await fillForm(page, firstSuperuser, "krotkie")
  await submit(page)

  await expect(page.getByText("Hasło ma co najmniej 8 znaków")).toBeVisible()
})

test("Zalogowany użytkownik na /login wraca na stronę główną", async ({
  page,
}) => {
  await logIn(page, firstSuperuser, firstSuperuserPassword)

  await page.goto("/login")

  await page.waitForURL("/")
})

test("Wylogowanie i brak dostępu do chronionych stron", async ({ page }) => {
  await logIn(page, firstSuperuser, firstSuperuserPassword)

  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: "Log out" }).click()
  await page.waitForURL("/login")
  expect(await token(page)).toBeNull()

  await page.goto("/settings")
  await page.waitForURL("/login")
})

test("Zły token przekierowuje na /login", async ({ page }) => {
  await page.goto("/login")
  await page.evaluate(() => {
    localStorage.setItem("access_token", "zly_token")
  })

  await page.goto("/settings")

  await page.waitForURL("/login")
})
