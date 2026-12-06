import { expect, type Page, test } from "@playwright/test"

import { firstSuperuser } from "./config.ts"
import { randomEmail, randomPassword } from "./utils/random"

// Testy rejestracji przez frontend: prawdziwa przeglądarka, frontend i backend.
test.use({ storageState: { cookies: [], origins: [] } })

const BIRTH_DATE = "1995-03-14"
const API = `${process.env.VITE_API_URL}/api/v1`

// data przesunięta o days dni od dziś, w formacie RRRR-MM-DD
const shiftedDate = (days: number) => {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return d.toLocaleDateString("sv-SE")
}

const fillForm = async (
  page: Page,
  fullName: string,
  email: string,
  password: string,
  confirmPassword: string,
  birthDate = BIRTH_DATE,
) => {
  await page.getByTestId("full-name-input").fill(fullName)
  await page.getByTestId("email-input").fill(email)
  await page.getByTestId("birth-date-input").fill(birthDate)
  await page.getByTestId("password-input").fill(password)
  await page.getByTestId("confirm-password-input").fill(confirmPassword)
}

const submit = (page: Page) =>
  page.getByRole("button", { name: "Zarejestruj", exact: true }).click()

const signUp = async (page: Page, email: string, password: string) => {
  await page.goto("/signup")
  await fillForm(page, "Gracz Testowy", email, password, password)
  await submit(page)
}

test("Pola są widoczne, puste i edytowalne", async ({ page }) => {
  await page.goto("/signup")

  for (const id of [
    "full-name-input",
    "email-input",
    "birth-date-input",
    "password-input",
    "confirm-password-input",
  ]) {
    const input = page.getByTestId(id)
    await expect(input).toBeVisible()
    await expect(input).toHaveValue("")
    await expect(input).toBeEditable()
  }
})

test("Widać nagłówek, przycisk Zarejestruj i link do logowania", async ({
  page,
}) => {
  await page.goto("/signup")

  await expect(page.getByRole("heading", { name: "Rejestracja" })).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Zarejestruj", exact: true }),
  ).toBeVisible()
  await expect(page.getByRole("link", { name: "Zaloguj się" })).toBeVisible()
})

test("Link do logowania prowadzi na /login", async ({ page }) => {
  await page.goto("/signup")

  await page.getByRole("link", { name: "Zaloguj się" }).click()

  await expect(page).toHaveURL("/login")
})

test("Rejestracja przenosi na stronę logowania", async ({ page }) => {
  await signUp(page, randomEmail(), randomPassword())

  await page.waitForURL("/login")
  await expect(page.getByRole("heading", { name: "Zaloguj się" })).toBeVisible()
})

test("Pełna ścieżka: rejestracja, potem logowanie nowym kontem", async ({
  page,
}) => {
  const email = randomEmail()
  const password = randomPassword()

  await signUp(page, email, password)
  await page.waitForURL("/login")
  // czekamy, aż formularz logowania zastąpi formularz rejestracji
  await expect(page.getByRole("heading", { name: "Zaloguj się" })).toBeVisible()

  await page.getByTestId("email-input").fill(email)
  await page.getByTestId("password-input").fill(password)
  await page.getByRole("button", { name: "Zaloguj", exact: true }).click()

  await page.waitForURL("/")
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  expect(token).toBeTruthy()
})

test("Zajęty e-mail: błąd i zostajemy na /signup", async ({ page }) => {
  const email = randomEmail()
  const password = randomPassword()
  await signUp(page, email, password)
  await page.waitForURL("/login")

  await signUp(page, email, password)

  await expect(
    page.getByText("The user with this email already exists in the system"),
  ).toBeVisible()
  await expect(page).toHaveURL("/signup")
})

test("E-mail administratora jest zajęty", async ({ page }) => {
  await signUp(page, firstSuperuser, randomPassword())

  await expect(
    page.getByText("The user with this email already exists in the system"),
  ).toBeVisible()
})

test("Niepoprawny e-mail: komunikat formularza", async ({ page }) => {
  await signUp(page, "to-nie-email", "haslo12345")

  await expect(page.getByText("Podaj poprawny adres e-mail")).toBeVisible()
  await expect(page).toHaveURL("/signup")
})

test("Za krótkie hasło: komunikat formularza", async ({ page }) => {
  await signUp(page, randomEmail(), "slabe")

  await expect(
    page.getByText("Hasło musi mieć co najmniej 8 znaków"),
  ).toBeVisible()
  await expect(page).toHaveURL("/signup")
})

test("Różne hasła: komunikat formularza", async ({ page }) => {
  await page.goto("/signup")
  await fillForm(
    page,
    "Gracz Testowy",
    randomEmail(),
    "haslo12345",
    "inne12345",
  )
  await submit(page)

  await expect(page.getByText("Hasła nie są takie same")).toBeVisible()
  await expect(page).toHaveURL("/signup")
})

test("Puste pola: komunikaty formularza", async ({ page }) => {
  await page.goto("/signup")
  await submit(page)

  await expect(page.getByText("Podaj imię")).toBeVisible()
  await expect(page.getByText("Podaj poprawny adres e-mail")).toBeVisible()
  await expect(page.getByText("Podaj datę urodzenia")).toBeVisible()
  await expect(page.getByText("Podaj hasło")).toBeVisible()
  await expect(page.getByText("Powtórz hasło", { exact: true })).toHaveCount(2)
  await expect(page).toHaveURL("/signup")
})

// --- data urodzenia ----------------------------------------------------------

test("Data urodzenia trafia do bazy", async ({ page, request }) => {
  const email = randomEmail()
  const password = randomPassword()
  await page.goto("/signup")
  await fillForm(page, "Gracz Testowy", email, password, password, "1987-11-02")
  await submit(page)
  await page.waitForURL("/login")

  const login = await request.post(`${API}/login/access-token`, {
    form: { username: email, password },
  })
  const { access_token } = await login.json()
  const me = await request.get(`${API}/users/me`, {
    headers: { Authorization: `Bearer ${access_token}` },
  })
  expect((await me.json()).birth_date).toBe("1987-11-02")
})

test("Urodzony dziś może się zarejestrować", async ({ page }) => {
  const password = randomPassword()
  await page.goto("/signup")
  await fillForm(
    page,
    "Gracz",
    randomEmail(),
    password,
    password,
    shiftedDate(0),
  )
  await submit(page)

  await page.waitForURL("/login")
})

test("Brak daty urodzenia: komunikat formularza", async ({ page }) => {
  const password = randomPassword()
  await page.goto("/signup")
  await fillForm(page, "Gracz", randomEmail(), password, password, "")
  await submit(page)

  await expect(page.getByText("Podaj datę urodzenia")).toBeVisible()
  await expect(page).toHaveURL("/signup")
})

test("Data z przyszłości: komunikat formularza", async ({ page }) => {
  const password = randomPassword()
  await page.goto("/signup")
  await fillForm(
    page,
    "Gracz",
    randomEmail(),
    password,
    password,
    shiftedDate(1),
  )
  await submit(page)

  await expect(
    page.getByText("Data urodzenia nie może być z przyszłości"),
  ).toBeVisible()
  await expect(page).toHaveURL("/signup")
})

test("Data sprzed 1900: komunikat formularza", async ({ page }) => {
  const password = randomPassword()
  await page.goto("/signup")
  await fillForm(page, "Gracz", randomEmail(), password, password, "1899-12-31")
  await submit(page)

  await expect(
    page.getByText("Data urodzenia nie może być wcześniejsza niż 1900 rok"),
  ).toBeVisible()
  await expect(page).toHaveURL("/signup")
})
