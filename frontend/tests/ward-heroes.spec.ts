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

// Bohaterowie z paska na łóżka lecznicy, do cel psychiatryka i na 4 pola
// wyprawy (te same co na arenie). Nowy gracz ma Maga i Tanka na pasku.
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`
let token = ""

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

const auth = () => ({ Authorization: `Bearer ${token}` })

/** Ustawia poziom budynku (liczbę odblokowanych miejsc) przez admina. */
async function unlockPlaces(
  request: APIRequestContext,
  building: "infirmary" | "psychiatric",
  level: number,
) {
  let playerId = 0
  await expect
    .poll(async () => {
      const r = await request.get(`${API}/game/player`, { headers: auth() })
      playerId = r.ok() ? (await r.json()).id : 0
      return playerId
    })
    .toBeGreaterThan(0)
  const r = await request.put(
    `${API}/admin/game/players/${playerId}/buildings/${building}`,
    { headers: await adminHeaders(), data: { level } },
  )
  expect(r.ok()).toBe(true)
}

/** Ustawia graczowi złoto (przez admina: dodaje różnicę). */
async function setGold(request: APIRequestContext, amount: number) {
  const player = await (
    await request.get(`${API}/game/player`, { headers: auth() })
  ).json()
  const r = await request.post(`${API}/admin/game/players/${player.id}/gold`, {
    headers: await adminHeaders(),
    data: { amount: amount - player.gold },
  })
  expect(r.ok()).toBe(true)
}

const goldInApi = async (request: APIRequestContext) =>
  (await (await request.get(`${API}/game/player`, { headers: auth() })).json())
    .gold

/** Id bohaterów na liście w API, po kolei. */
const listInApi = async (request: APIRequestContext, list: string) =>
  (
    await (
      await request.get(`${API}/game/lists/${list}`, { headers: auth() })
    ).json()
  ).map((h: { id: number }) => h.id)

const drag = async (page: Page, from: Locator, to: Locator) => {
  const a = await from.boundingBox()
  const b = await to.boundingBox()
  if (!a || !b) throw new Error("brak źródła albo celu")
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2)
  await page.mouse.down()
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 10 })
  await page.mouse.up()
}

const barHeroes = (page: Page) =>
  page.getByTestId("hero-bar").getByTestId("hero")

for (const ward of [
  { name: "Lecznica", path: "/infirmary", list: "infirmary", place: "bed" },
  {
    name: "Psychiatryk",
    path: "/psychiatric",
    list: "psychiatric",
    place: "cell",
  },
] as const) {
  const place = (page: Page, i: number) =>
    page.getByTestId(`${ward.place}-${i}`)

  test(`${ward.name}: bohater z paska na wolne miejsce`, async ({
    page,
    request,
  }) => {
    await page.goto(ward.path)
    await expect(barHeroes(page)).toHaveCount(2)
    const id = await barHeroes(page).first().getAttribute("data-hero")

    await drag(page, barHeroes(page).first(), place(page, 0))

    await expect(place(page, 0)).toHaveAttribute("data-hero", id ?? "")
    await expect(place(page, 0).getByTestId("hero")).toBeVisible()
    await expect(barHeroes(page)).toHaveCount(1)
    await expect.poll(() => listInApi(request, ward.list)).toEqual([Number(id)])
    // po odświeżeniu nadal na miejscu
    await page.reload()
    await expect(place(page, 0)).toHaveAttribute("data-hero", id ?? "")
  })

  test(`${ward.name}: z miejsca poza miejsca wraca na pasek`, async ({
    page,
    request,
  }) => {
    await page.goto(ward.path)
    await drag(page, barHeroes(page).first(), place(page, 0))
    await expect(barHeroes(page)).toHaveCount(1)
    const bar = page.getByTestId("hero-count")

    await drag(page, place(page, 0).getByTestId("hero"), bar)

    await expect(barHeroes(page)).toHaveCount(2)
    await expect(place(page, 0)).not.toHaveAttribute("data-hero")
    await expect.poll(() => listInApi(request, ward.list)).toEqual([])
  })

  test(`${ward.name}: na zablokowane miejsce nic się nie dzieje`, async ({
    page,
    request,
  }) => {
    await page.goto(ward.path)
    await expect(place(page, 1)).toHaveAttribute("data-locked", "true")

    await drag(page, barHeroes(page).first(), place(page, 1))

    await expect(barHeroes(page)).toHaveCount(2)
    await expect.poll(() => listInApi(request, ward.list)).toEqual([])
  })

  test(`${ward.name}: z paska na zajęte miejsce nic się nie dzieje`, async ({
    page,
    request,
  }) => {
    await page.goto(ward.path)
    await drag(page, barHeroes(page).first(), place(page, 0))
    await expect(barHeroes(page)).toHaveCount(1)
    const first = await place(page, 0).getAttribute("data-hero")

    await drag(page, barHeroes(page).first(), place(page, 0))

    await expect(barHeroes(page)).toHaveCount(1)
    await expect(place(page, 0)).toHaveAttribute("data-hero", first ?? "")
    await expect
      .poll(() => listInApi(request, ward.list))
      .toEqual([Number(first)])
  })

  test(`${ward.name}: dwa zajęte miejsca zamieniają się`, async ({
    page,
    request,
  }) => {
    await unlockPlaces(request, ward.list, 2)
    await setGold(request, 5000) // dwa pobyty
    await page.goto(ward.path)
    await expect(place(page, 1)).not.toHaveAttribute("data-locked")
    await drag(page, barHeroes(page).first(), place(page, 0))
    await expect(barHeroes(page)).toHaveCount(1)
    await drag(page, barHeroes(page).first(), place(page, 1))
    await expect(barHeroes(page)).toHaveCount(0)
    await expect(place(page, 1)).toHaveAttribute("data-hero", /\d+/)
    const a = await place(page, 0).getAttribute("data-hero")
    const b = await place(page, 1).getAttribute("data-hero")

    await drag(page, place(page, 0).getByTestId("hero"), place(page, 1))

    await expect(place(page, 0)).toHaveAttribute("data-hero", b ?? "")
    await expect(place(page, 1)).toHaveAttribute("data-hero", a ?? "")
  })
}

for (const ward of [
  { name: "Lecznica", path: "/infirmary", place: "bed-0", cost: 500 },
  { name: "Psychiatryk", path: "/psychiatric", place: "cell-0", cost: 800 },
] as const) {
  test(`${ward.name}: wejście kosztuje ${ward.cost}, wyjście zwraca złoto`, async ({
    page,
    request,
  }) => {
    await page.goto(ward.path)
    await expect(page.getByTestId("gold-amount")).toHaveText("1000")
    await expect(barHeroes(page)).toHaveCount(2)

    await drag(page, barHeroes(page).first(), page.getByTestId(ward.place))

    // licznik od razu, serwer po chwili
    await expect(page.getByTestId("gold-amount")).toHaveText(
      String(1000 - ward.cost),
      { timeout: 150 },
    )
    await expect.poll(() => goldInApi(request)).toBe(1000 - ward.cost)

    await drag(
      page,
      page.getByTestId(ward.place).getByTestId("hero"),
      page.getByTestId("hero-count"),
    )

    await expect(page.getByTestId("gold-amount")).toHaveText("1000", {
      timeout: 150,
    })
    await expect.poll(() => goldInApi(request)).toBe(1000)
    await expect(barHeroes(page)).toHaveCount(2)
  })

  test(`${ward.name}: za mało złota, bohater zostaje na pasku`, async ({
    page,
    request,
  }) => {
    await unlockPlaces(request, "infirmary", 1) // profil gotowy
    await setGold(request, ward.cost - 1)
    await page.goto(ward.path)
    await expect(page.getByTestId("gold-amount")).toHaveText(
      String(ward.cost - 1),
    )

    await drag(page, barHeroes(page).first(), page.getByTestId(ward.place))

    await expect(page.getByText("Za mało złota")).toBeVisible()
    await expect(barHeroes(page)).toHaveCount(2)
    await expect(page.getByTestId(ward.place)).not.toHaveAttribute("data-hero")
    await expect(page.getByTestId("gold-amount")).toHaveText(
      String(ward.cost - 1),
    )
    expect(await listInApi(request, ward.path.slice(1))).toEqual([])
    expect(await goldInApi(request)).toBe(ward.cost - 1)
  })
}

test("Dokładnie tyle złota, ile kosztuje pobyt: udaje się", async ({
  page,
  request,
}) => {
  await unlockPlaces(request, "infirmary", 1)
  await setGold(request, 500)
  await page.goto("/infirmary")
  await expect(page.getByTestId("gold-amount")).toHaveText("500")

  await drag(page, barHeroes(page).first(), page.getByTestId("bed-0"))

  await expect(page.getByTestId("bed-0")).toHaveAttribute("data-hero", /\d+/)
  await expect(page.getByTestId("gold-amount")).toHaveText("0")
  await expect.poll(() => goldInApi(request)).toBe(0)
})

test("Lecznica → psychiatryk przez pasek nie gubi bohatera", async ({
  page,
  request,
}) => {
  await unlockPlaces(request, "infirmary", 1) // profil gotowy
  await setGold(request, 5000) // pobyt w obu budynkach
  await page.goto("/infirmary")
  await drag(page, barHeroes(page).first(), page.getByTestId("bed-0"))
  await expect(barHeroes(page)).toHaveCount(1)

  await page.goto("/psychiatric")
  await drag(page, barHeroes(page).first(), page.getByTestId("cell-0"))
  await expect(barHeroes(page)).toHaveCount(0)

  await expect.poll(() => listInApi(request, "infirmary")).toHaveLength(1)
  await expect.poll(() => listInApi(request, "psychiatric")).toHaveLength(1)
  await expect(page.getByTestId("hero-count")).toHaveText("Bohaterowie: 0/16")
})

test("Wyprawa: 4 pola jak na arenie, ta sama drużyna", async ({ page }) => {
  await page.goto("/expedition")
  for (const i of [0, 1, 2, 3]) {
    await expect(page.getByTestId(`arena-slot-${i}`)).toContainText(
      `Pole ${i + 1}`,
    )
  }
  // tylko arena ma napis „Walcz”
  await expect(page.getByTestId("fight-button")).toHaveCount(0)
  const id = await barHeroes(page).first().getAttribute("data-hero")

  await drag(page, barHeroes(page).first(), page.getByTestId("arena-slot-2"))

  await expect(page.getByTestId("arena-slot-2")).toHaveAttribute(
    "data-hero",
    id ?? "",
  )
  // na arenie ten sam bohater na tym samym polu
  await page.goto("/arena")
  await expect(page.getByTestId("arena-slot-2")).toHaveAttribute(
    "data-hero",
    id ?? "",
  )
})

test("Wyprawa: pola leżą jak na arenie", async ({ page }) => {
  // pasek bohaterów wczytany: od niego zależy wysokość grafiki
  await page.goto("/arena")
  await expect(barHeroes(page)).toHaveCount(2)
  const arena = await page.getByTestId("arena-slot-0").boundingBox()
  await page.goto("/expedition")
  await expect(barHeroes(page)).toHaveCount(2)
  const expedition = await page.getByTestId("arena-slot-0").boundingBox()
  expect(expedition).toEqual(arena)
})
