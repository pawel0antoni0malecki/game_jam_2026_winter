import {
  type APIRequestContext,
  expect,
  type Locator,
  type Page,
  test,
} from "@playwright/test"

import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Podstrona ekwipunku: grafika półki i podświetlanie przegródek.
// Korzysta z zalogowanego administratora (auth.setup.ts).

const drawers = '[data-testid^="hotspot-"]'

test("Ekwipunek ma 24 przegródki (6 x 4)", async ({ page }) => {
  await page.goto("/items")

  await expect(page.locator(drawers)).toHaveCount(24)
})

test("Najechanie podświetla przegródkę w 10% (przezroczystość 90%)", async ({
  page,
}) => {
  await page.goto("/items")
  const drawer = page.getByTestId("hotspot-8")
  const background = () =>
    drawer.evaluate((e) => getComputedStyle(e).backgroundColor)

  expect(await background()).toBe("rgba(0, 0, 0, 0)")
  await drawer.hover()
  await expect.poll(background).toMatch(/\/ 0\.1\)$|, 0\.1\)$/)
})

test("Podświetlona jest tylko przegródka pod myszą", async ({ page }) => {
  await page.goto("/items")
  await page.getByTestId("hotspot-0").hover()

  const other = await page
    .getByTestId("hotspot-23")
    .evaluate((e) => getComputedStyle(e).backgroundColor)
  expect(other).toBe("rgba(0, 0, 0, 0)")
})

test("Przegródki mają zaokrąglone rogi", async ({ page }) => {
  await page.goto("/items")

  const radius = await page
    .getByTestId("hotspot-0")
    .evaluate((e) => getComputedStyle(e).borderRadius)
  expect(Number.parseFloat(radius)).toBeGreaterThan(0)
})

test("Dashboard nie ma przegródek", async ({ page }) => {
  await page.goto("/")

  await expect(page.locator(drawers)).toHaveCount(0)
})

// --- artefakt miesiąca urodzenia w pierwszej przegródce -------------------------

test.describe("Artefakt startowy na półce", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  const API = `${process.env.VITE_API_URL}/api/v1`

  // nowe konto urodzone w lipcu (artefakt 7: Kamień Szybkości); profil gry
  // zakłada się sam przy pierwszym logowaniu
  let token: string | null = null
  test.beforeEach(async ({ page, request }) => {
    const email = randomEmail()
    const password = randomPassword()
    await request.post(`${API}/users/signup`, {
      data: {
        email,
        password,
        full_name: "Wędrowiec",
        birth_date: "1995-07-04",
      },
    })
    await logInUser(page, email, password)
    token = await page.evaluate(() => localStorage.getItem("access_token"))
  })

  test("Pierwsze logowanie zakłada profil gry z imieniem jako nickiem", async ({
    request,
  }) => {
    await expect
      .poll(async () => {
        const r = await request.get(`${API}/game/player`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        return r.ok() ? (await r.json()).nick : null
      })
      .toBe("Wędrowiec")
  })

  test("Artefakt leży w pierwszej przegródce", async ({ page }) => {
    await page.goto("/items")

    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")
    await expect(page.locator("[data-artifact]")).toHaveCount(1)
  })

  test("Najechanie pokazuje nazwę i opis artefaktu", async ({ page }) => {
    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")

    await first.hover()

    const tooltip = page.getByRole("tooltip")
    await expect(tooltip).toContainText("Kamień Szybkości")
    await expect(tooltip).toContainText("porusza się żwawiej")
    // co artefakt robi
    await expect(tooltip.getByTestId("artifact-effects")).toContainText(
      "Szybkość +2",
    )
    await expect(tooltip).toContainText(
      "Działa, gdy postać ma artefakt założony",
    )
  })

  // przeciąga myszą środek jednego elementu na środek drugiego albo w punkt
  const drag = async (
    page: Page,
    from: Locator,
    to: Locator | { x: number; y: number },
  ) => {
    const a = await from.boundingBox()
    if (!a) throw new Error("brak elementu źródłowego")
    let end = to as { x: number; y: number }
    if (!("x" in to)) {
      const b = await to.boundingBox()
      if (!b) throw new Error("brak elementu docelowego")
      end = { x: b.x + b.width / 2, y: b.y + b.height / 2 }
    }
    await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2)
    await page.mouse.down()
    await page.mouse.move(end.x, end.y, { steps: 10 })
    await page.mouse.up()
  }

  const artifactsInApi = async (request: APIRequestContext) => {
    const r = await request.get(`${API}/game/artifacts`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    return (await r.json()) as {
      artifact: { x: number | null; y: number | null }
    }[]
  }

  test("Przeciągnięty do innej szuflady przeskakuje do niej", async ({
    page,
    request,
  }) => {
    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")

    // szuflada 9: kolumna 3, rząd 1 (liczone od 0) -> pole (3, 1)
    await drag(page, first, page.getByTestId("hotspot-9"))

    await expect(page.getByTestId("hotspot-9")).toHaveAttribute(
      "data-artifact",
      "7",
    )
    await expect(first).not.toHaveAttribute("data-artifact")
    await expect
      .poll(async () => (await artifactsInApi(request))[0]?.artifact)
      .toEqual(expect.objectContaining({ x: 3, y: 1 }))
  })

  test("Podczas przeciągania artefakt idzie za kursorem", async ({ page }) => {
    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")
    const box = await first.boundingBox()
    if (!box) throw new Error("brak przegródki")

    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
    await page.mouse.down()
    await page.mouse.move(box.x + 300, box.y + 200, { steps: 5 })

    await expect(page.getByTestId("artifact-ghost")).toBeVisible()
    await page.mouse.up()
    await expect(page.getByTestId("artifact-ghost")).toHaveCount(0)
  })

  test("Kliknięcie bez przeciągania nic nie zmienia", async ({ page }) => {
    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")

    await first.click()

    await expect(first).toHaveAttribute("data-artifact", "7")
  })

  // pozycja artefaktu na stronie (indeks szuflady) i w bazie (x, y)
  const stays = async (page: Page, request: APIRequestContext) => {
    await expect(page.getByTestId("hotspot-0")).toHaveAttribute(
      "data-artifact",
      "7",
    )
    await expect(page.locator("[data-artifact]")).toHaveCount(1)
    await expect
      .poll(async () => (await artifactsInApi(request))[0]?.artifact)
      .toEqual(expect.objectContaining({ x: 0, y: 0 }))
  }

  test("Upuszczony na belce między szufladami wraca na miejsce", async ({
    page,
    request,
  }) => {
    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")
    const a = await first.boundingBox()
    const b = await page.getByTestId("hotspot-1").boundingBox()
    if (!a || !b) throw new Error("brak przegródek")

    // środek pionowej belki między 1. a 2. szufladą
    await drag(page, first, {
      x: (a.x + a.width + b.x) / 2,
      y: a.y + a.height / 2,
    })

    await stays(page, request)
  })

  test("Upuszczony na ramie półki wraca na miejsce", async ({
    page,
    request,
  }) => {
    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")
    const shelf = await page.locator("[data-shelf]").boundingBox()
    if (!shelf) throw new Error("brak półki")

    // górna belka ramy, nad szufladami, ale wciąż na grafice
    await drag(page, first, { x: shelf.x + shelf.width / 2, y: shelf.y + 8 })

    await stays(page, request)
  })

  test("Na szufladę z innym artefaktem: zamieniają się miejscami", async ({
    page,
    request,
  }) => {
    // drugi artefakt (9: Zwierciadło Mściciela) od administratora, na pole (4, 1)
    const auth = { Authorization: `Bearer ${token}` }
    // profil gry zakłada strona po zalogowaniu: czekamy, aż powstanie
    let playerId = 0
    await expect
      .poll(async () => {
        const r = await request.get(`${API}/game/player`, { headers: auth })
        playerId = r.ok() ? (await r.json()).id : 0
        return playerId
      })
      .toBeGreaterThan(0)
    const admin = await request.post(`${API}/login/access-token`, {
      form: { username: firstSuperuser, password: firstSuperuserPassword },
    })
    const adminAuth = {
      Authorization: `Bearer ${(await admin.json()).access_token}`,
    }
    const granted = await request.post(
      `${API}/admin/game/players/${playerId}/artifacts`,
      { headers: adminAuth, data: { definition_id: 9, count: 1 } },
    )
    const [secondId] = (await granted.json()).value
    await request.put(`${API}/game/artifacts/${secondId}/position`, {
      headers: auth,
      data: { x: 4, y: 1 },
    })

    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    const target = page.getByTestId("hotspot-10") // kolumna 4, rząd 1
    await expect(first).toHaveAttribute("data-artifact", "7")
    await expect(target).toHaveAttribute("data-artifact", "9")

    await drag(page, first, target)

    await expect(target).toHaveAttribute("data-artifact", "7")
    await expect(first).toHaveAttribute("data-artifact", "9")
    await page.reload()
    await expect(target).toHaveAttribute("data-artifact", "7")
    await expect(first).toHaveAttribute("data-artifact", "9")
  })

  test("Przeciągnięty poza grafikę półki znika z ekwipunku", async ({
    page,
    request,
  }) => {
    await page.goto("/items")
    const first = page.getByTestId("hotspot-0")
    await expect(first).toHaveAttribute("data-artifact", "7")

    // lewy pasek, poza grafiką półki
    await drag(page, first, { x: 120, y: 500 })

    await expect(page.locator("[data-artifact]")).toHaveCount(0)
    await expect.poll(() => artifactsInApi(request)).toEqual([])
    // po odświeżeniu też go nie ma
    await page.reload()
    await expect(page.locator(drawers)).toHaveCount(24)
    await expect(page.locator("[data-artifact]")).toHaveCount(0)
  })
})

test("Administrator (bez daty urodzenia) ma pustą półkę", async ({ page }) => {
  await page.goto("/items")

  await expect(page.locator(drawers)).toHaveCount(24)
  await expect(page.locator("[data-artifact]")).toHaveCount(0)
})
