import {
  type APIRequestContext,
  expect,
  type Locator,
  type Page,
  test,
} from "@playwright/test"

import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Ekspedycja: 4 pola na drużynę i czerwony napis „Wyrusz”, który rozpoczyna
// wyprawę; w trakcie wyprawy „Zawróć” ją kończy (porzucenie).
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

const drag = async (page: Page, from: Locator, to: Locator) => {
  const a = await from.boundingBox()
  const b = await to.boundingBox()
  if (!a || !b) throw new Error("brak źródła albo celu")
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2)
  await page.mouse.down()
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 8 })
  await page.mouse.up()
}

const barHeroes = (page: Page) =>
  page.getByTestId("hero-bar").getByTestId("hero")
const slot = (page: Page, i: number) => page.getByTestId(`arena-slot-${i}`)
const expeditionInApi = async (request: APIRequestContext) =>
  (await request.get(`${API}/game/expedition`, { headers: auth() })).json()

/** Bohater z paska na pole 1 (i czekanie, aż serwer to zapisze). */
async function heroOnSlot(page: Page, request: APIRequestContext) {
  await expect(barHeroes(page)).toHaveCount(2)
  await drag(page, barHeroes(page).first(), slot(page, 0))
  await expect(slot(page, 0)).toHaveAttribute("data-hero", /\d+/)
  await expect
    .poll(
      async () =>
        (
          await (
            await request.get(`${API}/game/lists/expedition`, {
              headers: auth(),
            })
          ).json()
        ).length,
    )
    .toBe(1)
}

test("Czerwony napis Wyrusz pod polami", async ({ page }) => {
  await page.goto("/expedition")
  const go = page.getByTestId("depart-button")

  await expect(go).toHaveText("Wyrusz")
  const color = await go.evaluate((e) => getComputedStyle(e).color)
  const [r, g, b] = color.match(/\d+/g)?.map(Number) ?? []
  expect(r).toBeGreaterThan(150)
  expect(g).toBeLessThan(80)
  expect(b).toBeLessThan(80)
  const slotBox = await slot(page, 0).boundingBox()
  const goBox = await go.boundingBox()
  expect(goBox?.y ?? 0).toBeGreaterThan(
    (slotBox?.y ?? 0) + (slotBox?.height ?? 0),
  )
})

test("Wyrusz bez bohaterów: komunikat, wyprawa się nie zaczyna", async ({
  page,
  request,
}) => {
  await page.goto("/expedition")

  await page.getByTestId("depart-button").click()

  await expect(
    page.getByText("Umieść na polach wyprawy co najmniej jednego bohatera"),
  ).toBeVisible()
  expect(await expeditionInApi(request)).toBeNull()
})

test("Wyrusz z bohaterem rozpoczyna wyprawę", async ({ page, request }) => {
  await page.goto("/expedition")
  await heroOnSlot(page, request)

  await page.getByTestId("depart-button").click()

  // przejście na mapę lochu; w ekspedycji stan wyprawy
  await expect(page).toHaveURL(/\/dungeon$/)
  await page.goto("/expedition")
  await expect(page.getByTestId("expedition-status")).toHaveText(
    /Wyprawa w toku · poziom \d+/,
  )
  await expect(page.getByTestId("depart-button")).toHaveCount(0)
  await expect.poll(() => expeditionInApi(request)).not.toBeNull()
  // po odświeżeniu wyprawa nadal trwa
  await page.reload()
  await expect(page.getByTestId("expedition-status")).toBeVisible()
})

test("W trakcie wyprawy bohater nie zejdzie z pola", async ({
  page,
  request,
}) => {
  await page.goto("/expedition")
  await heroOnSlot(page, request)
  await page.getByTestId("depart-button").click()
  await expect(page).toHaveURL(/\/dungeon$/)
  await page.goto("/expedition")
  await expect(page.getByTestId("expedition-status")).toBeVisible()
  // pole wczytane z bohaterem, zanim odczytamy jego id
  await expect(slot(page, 0)).toHaveAttribute("data-hero", /\d+/)
  const id = await slot(page, 0).getAttribute("data-hero")

  await drag(
    page,
    slot(page, 0).getByTestId("hero"),
    page.getByTestId("hero-count"),
  )

  // serwer odmawia; po wczytaniu list bohater wraca na pole
  await expect(slot(page, 0)).toHaveAttribute("data-hero", id ?? "")
  await expect(barHeroes(page)).toHaveCount(1)
})

test("Zawróć kończy wyprawę i znów widać Wyrusz", async ({ page, request }) => {
  await page.goto("/expedition")
  await heroOnSlot(page, request)
  await page.getByTestId("depart-button").click()
  await expect(page).toHaveURL(/\/dungeon$/)
  await page.goto("/expedition")
  await expect(page.getByTestId("expedition-status")).toBeVisible()

  await page.getByTestId("retreat-button").click()

  await expect(page.getByTestId("depart-button")).toBeVisible()
  await expect(page.getByTestId("expedition-status")).toHaveCount(0)
  await expect.poll(() => expeditionInApi(request)).toBeNull()
  // bohater zostaje w drużynie wyprawy i znów można nim ruszać
  await expect(slot(page, 0)).toHaveAttribute("data-hero", /\d+/)
  await drag(
    page,
    slot(page, 0).getByTestId("hero"),
    page.getByTestId("hero-count"),
  )
  await expect(barHeroes(page)).toHaveCount(2)
})

test("Arena nie ma napisu Wyrusz", async ({ page }) => {
  await page.goto("/arena")
  await expect(page.getByTestId("fight-button")).toBeVisible()
  await expect(page.getByTestId("depart-button")).toHaveCount(0)
})
