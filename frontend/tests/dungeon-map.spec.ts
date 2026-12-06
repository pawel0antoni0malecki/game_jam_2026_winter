import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"

import {
  atEnd,
  DUNGEON_LAYERS,
  generateDungeon,
  leaveRoom,
  moveTo,
  newDungeonState,
  ROOM_COUNT,
  reachable,
  roomOf,
} from "../src/lib/dungeon"
import { canTarget, isPassive, targetLabel } from "../src/lib/targeting"
import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// --- generator mapy (bez przeglądarki) --------------------------------------------

test.describe("Generator mapy lochu", () => {
  const seeds = Array.from({ length: 300 }, (_, i) => i * 7919 + 1)

  test("Warstwy: jedno wejście, jeden koniec, w środku 2-4 węzły", () => {
    for (const seed of seeds) {
      const { layers } = generateDungeon(seed)
      expect(layers).toHaveLength(DUNGEON_LAYERS)
      expect(layers[0]).toHaveLength(1)
      expect(layers[0][0].difficulty).toBe("start")
      expect(layers[layers.length - 1]).toHaveLength(1)
      expect(layers[layers.length - 1][0].difficulty).toBe("hard")
      for (const layer of layers.slice(1, -1)) {
        expect(layer.length).toBeGreaterThanOrEqual(2)
        expect(layer.length).toBeLessThanOrEqual(4)
        for (const n of layer) {
          expect(["easy", "medium", "hard"]).toContain(n.difficulty)
        }
      }
    }
  })

  test("Krawędzie tylko do następnej warstwy, każdy węzeł ma wejście i wyjście", () => {
    for (const seed of seeds) {
      const { layers, edges } = generateDungeon(seed)
      const layerOf = new Map(layers.flat().map((n) => [n.id, n.layer]))
      for (const [a, b] of edges) {
        expect((layerOf.get(b) ?? 0) - (layerOf.get(a) ?? 0)).toBe(1)
      }
      for (const n of layers.flat()) {
        if (n.layer > 0) expect(edges.some(([, b]) => b === n.id)).toBe(true)
        if (n.layer < DUNGEON_LAYERS - 1)
          expect(edges.some(([a]) => a === n.id)).toBe(true)
      }
    }
  })

  test("Krawędzie się nie krzyżują", () => {
    for (const seed of seeds) {
      const { layers, edges } = generateDungeon(seed)
      const idx = new Map(layers.flat().map((n) => [n.id, n]))
      for (const [a, b] of edges) {
        for (const [c, d] of edges) {
          const [na, nb, nc, nd] = [a, b, c, d].map((id) => idx.get(id))
          if (!na || !nb || !nc || !nd || na.layer !== nc.layer) continue
          // a nad c, ale b pod d: krzyżowanie
          const crossing =
            (na.index < nc.index && nb.index > nd.index) ||
            (na.index > nc.index && nb.index < nd.index)
          expect(crossing, `ziarno ${seed}: ${a}>${b} i ${c}>${d}`).toBe(false)
        }
      }
    }
  })

  test("Ta sama mapa dla tego samego ziarna, różne dla różnych", () => {
    expect(generateDungeon(42)).toEqual(generateDungeon(42))
    const distinct = new Set(
      seeds.map((s) => JSON.stringify(generateDungeon(s))),
    )
    expect(distinct.size).toBeGreaterThan(200)
  })

  test("Głębiej więcej trudnych węzłów", () => {
    let early = 0
    let late = 0
    for (const seed of seeds) {
      const { layers } = generateDungeon(seed)
      early += layers[1].filter((n) => n.difficulty === "hard").length
      late += layers[DUNGEON_LAYERS - 2].filter(
        (n) => n.difficulty === "hard",
      ).length
    }
    expect(late).toBeGreaterThan(early * 2)
  })

  test("Ruch tylko na połączony węzeł następnej warstwy, bez cofania", () => {
    let state = newDungeonState(5)
    const [first] = reachable(state)
    // nie da się skoczyć dwie warstwy dalej ani na niepołączony węzeł
    const far = state.map.layers[2][0].id
    expect(moveTo(state, far)).toBe(state)
    state = moveTo(state, first.id)
    expect(state.current).toBe(first.id)
    state = leaveRoom(state)
    // cofnięcie na wejście niemożliwe
    expect(moveTo(state, state.path[0])).toBe(state)
    // do końca zawsze się da dojść
    while (!atEnd(state))
      state = moveTo(leaveRoom(state), reachable(state)[0].id)
    expect(state.path).toHaveLength(DUNGEON_LAYERS)
    expect(reachable(state)).toEqual([])
  })
})

test.describe("Pokoje lochu", () => {
  const seeds = Array.from({ length: 200 }, (_, i) => i * 104729 + 3)

  test("Każdy węzeł poza wejściem ma pokój 1-8; wylosowane są wszystkie", () => {
    const seen = new Set<number>()
    for (const seed of seeds) {
      for (const node of generateDungeon(seed).layers.flat()) {
        if (node.difficulty === "start") {
          expect(roomOf(node)).toBeNull()
          continue
        }
        expect(node.room).toBeGreaterThanOrEqual(1)
        expect(node.room).toBeLessThanOrEqual(ROOM_COUNT)
        seen.add(node.room ?? 0)
      }
    }
    expect([...seen].sort()).toEqual([1, 2, 3, 4, 5, 6, 7, 8])
  })

  test("Mapa zapisana przed pokojami: pokój stały dla węzła", () => {
    const node = { id: "3-1", layer: 3, index: 1, difficulty: "easy" as const }
    const room = roomOf(node)
    expect(room).toBeGreaterThanOrEqual(1)
    expect(room).toBeLessThanOrEqual(ROOM_COUNT)
    expect(roomOf({ ...node })).toBe(room)
  })

  test("Wejście na węzeł otwiera pokój; dalej dopiero po powrocie na mapę", () => {
    let state = newDungeonState(11)
    expect(state.inRoom).toBeFalsy()
    state = moveTo(state, reachable(state)[0].id)
    expect(state.inRoom).toBe(true)
    // z pokoju nie da się iść dalej
    const next = reachable(state)[0].id
    expect(moveTo(state, next)).toBe(state)
    state = leaveRoom(state)
    expect(state.inRoom).toBe(false)
    expect(moveTo(state, next).current).toBe(next)
  })
})

// --- strona lochu --------------------------------------------------------------------

test.describe("Strona lochu", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  // pokoje bez wrogów: testy chodzenia po mapie (walka: osobne testy)
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      ;(window as unknown as { __peacefulRooms: boolean }).__peacefulRooms =
        true
    })
  })

  const API = `${process.env.VITE_API_URL}/api/v1`

  test.beforeEach(async ({ page, request }) => {
    const email = randomEmail()
    const password = randomPassword()
    await request.post(`${API}/users/signup`, {
      data: { email, password, birth_date: "1990-01-01" },
    })
    await logInUser(page, email, password)
  })

  const node = (page: Page, status: string) =>
    page.locator(`[data-testid="dungeon-node"][data-status="${status}"]`)
  const selected = (page: Page) =>
    page.locator('[data-testid="dungeon-node"][data-selected]')

  /** Wyjście z pokoju (nie ma w nim wrogów) z powrotem na mapę. */
  async function leave(page: Page) {
    await page.getByTestId("room-return").click()
    await expect(page.getByTestId("dungeon-room")).toHaveCount(0)
  }

  /** → na wybrany węzeł, a potem z jego pokoju z powrotem na mapę. */
  async function step(page: Page, layer: number) {
    await page.keyboard.press("ArrowRight")
    await expect(node(page, "current")).toHaveAttribute(
      "data-node",
      new RegExp(`^${layer}-`),
    )
    await expect(page.getByTestId("dungeon-room")).toBeVisible()
    await leave(page)
  }

  /** Bohater na pole wyprawy i „Wyrusz”: przejście na mapę lochu. */
  async function depart(page: Page) {
    await page.goto("/expedition")
    const hero = page.getByTestId("hero-bar").getByTestId("hero").first()
    await expect(hero).toBeVisible()
    const a = await hero.boundingBox()
    const b = await page.getByTestId("arena-slot-0").boundingBox()
    if (!a || !b) throw new Error("brak bohatera albo pola")
    await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2)
    await page.mouse.down()
    await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 8 })
    await page.mouse.up()
    await expect(page.getByTestId("arena-slot-0")).toHaveAttribute(
      "data-hero",
      /\d+/,
    )
    // ruch zapisany, zanim wyruszymy
    await page.waitForLoadState("networkidle")
    await page.getByTestId("depart-button").click()
    await expect(page).toHaveURL(/\/dungeon$/)
    await expect(page.getByTestId("dungeon")).toBeVisible()
  }

  test("Wyrusz przenosi na mapę: start niebieski, jeden wybrany ze złotą obwódką", async ({
    page,
  }) => {
    await depart(page)

    await expect(node(page, "current")).toHaveCount(1)
    await expect(node(page, "current")).toHaveAttribute(
      "data-difficulty",
      "start",
    )
    const fill = await node(page, "current")
      .locator('[data-role="node"]')
      .evaluate((e) => e.getAttribute("fill"))
    expect(fill).toBe("#3b7fd9")
    expect(await node(page, "reachable").count()).toBeGreaterThanOrEqual(2)
    await expect(selected(page)).toHaveCount(1)
    await expect(selected(page)).toHaveAttribute("data-status", "reachable")
    const ring = await selected(page)
      .locator("circle")
      .first()
      .getAttribute("stroke")
    expect(ring).toBe("#e0b34a")
    await expect(page.getByTestId("dungeon-legend")).toContainText("Średni")
  })

  test("Kolory węzłów według trudności", async ({ page }) => {
    await depart(page)
    const colors: Record<string, string> = {
      easy: "#3fae5a",
      medium: "#e08a2c",
      hard: "#c8231f",
    }
    const nodes = page.locator(
      '[data-testid="dungeon-node"]:not([data-status="current"])',
    )
    const count = await nodes.count()
    for (let i = 0; i < count; i++) {
      const n = nodes.nth(i)
      const difficulty = (await n.getAttribute("data-difficulty")) ?? ""
      const fill = await n.locator('[data-role="node"]').getAttribute("fill")
      expect(fill, difficulty).toBe(colors[difficulty])
    }
  })

  test("Strzałki ↑ ↓ zmieniają wybór, → przechodzi dalej", async ({ page }) => {
    await depart(page)
    const options = await node(page, "reachable").evaluateAll((els) =>
      els.map((e) => e.getAttribute("data-node")),
    )
    const first = await selected(page).getAttribute("data-node")

    await page.keyboard.press("ArrowDown")
    const second = await selected(page).getAttribute("data-node")
    expect(second).not.toBe(first)
    expect(options).toContain(second)
    await page.keyboard.press("ArrowUp")
    await expect(selected(page)).toHaveAttribute("data-node", first ?? "")

    await page.keyboard.press("ArrowDown")
    await page.keyboard.press("ArrowRight")

    await expect(node(page, "current")).toHaveAttribute(
      "data-node",
      second ?? "",
    )
    // niebieski bieżący, wejście odwiedzone
    await expect(
      page.locator('[data-testid="dungeon-node"][data-node="0-0"]'),
    ).toHaveAttribute("data-status", "visited")
  })

  test("Nie da się cofnąć ani skoczyć na niepołączony węzeł", async ({
    page,
  }) => {
    await depart(page)
    await page.keyboard.press("Enter")
    await expect(node(page, "current")).toHaveAttribute("data-node", /^1-/)
    await leave(page)
    const current = await node(page, "current").getAttribute("data-node")

    // kliknięcie wejścia (cofnięcie) i węzła z odległej warstwy: nic
    await page
      .locator('[data-testid="dungeon-node"][data-node="0-0"]')
      .dispatchEvent("click")
    await page
      .locator('[data-testid="dungeon-node"][data-node="5-0"]')
      .dispatchEvent("click")
    await page.keyboard.press("ArrowLeft")

    await expect(node(page, "current")).toHaveAttribute(
      "data-node",
      current ?? "",
    )
  })

  test("Kliknięcie osiągalnego węzła przechodzi na niego", async ({ page }) => {
    await depart(page)
    const target = node(page, "reachable").last()
    const id = await target.getAttribute("data-node")

    await target.dispatchEvent("click")

    await expect(node(page, "current")).toHaveAttribute("data-node", id ?? "")
  })

  test("Pozycja zostaje po odświeżeniu (zapis na serwerze)", async ({
    page,
  }) => {
    await depart(page)
    // dwa kroki (każdy przez pokój)
    await step(page, 1)
    await step(page, 2)
    const current = await node(page, "current").getAttribute("data-node")
    await page.waitForLoadState("networkidle")

    await page.reload()

    await expect(node(page, "current")).toHaveAttribute(
      "data-node",
      current ?? "",
    )
    await expect(node(page, "visited")).toHaveCount(2)
  })

  test("Wejście na węzeł otwiera jego pokój zamiast mapy", async ({ page }) => {
    await depart(page)
    await expect(page.getByTestId("dungeon-room")).toHaveCount(0)
    const target = await selected(page).getAttribute("data-node")

    await page.keyboard.press("ArrowRight")

    const room = page.getByTestId("dungeon-room")
    await expect(room).toBeVisible()
    await expect(room).toHaveAttribute("data-node", target ?? "")
    const number = Number(await room.getAttribute("data-room"))
    expect(number).toBeGreaterThanOrEqual(1)
    expect(number).toBeLessThanOrEqual(8)
    await expect(room).toContainText(`Pokój ${number}`)
    // mapa schowana pod pokojem
    await expect(page.getByRole("img", { name: "Mapa lochu" })).toBeHidden()
    // pokój na całym ekranie
    const box = await room.boundingBox()
    const view = page.viewportSize()
    if (!box || !view) throw new Error("brak pokoju")
    expect([box.x, box.y, box.width, box.height]).toEqual([
      0,
      0,
      view.width,
      view.height,
    ])
    // grafika z folderu pokoi albo podpowiedź, gdzie ją wrzucić
    await expect(
      room.locator(
        `[data-testid="room-image"][src="/assets/rooms/${number}.png"], [data-testid="room-missing"]`,
      ),
    ).toHaveCount(1)
    if (await room.getByTestId("room-missing").count())
      await expect(room.getByTestId("room-missing")).toContainText(
        `frontend/public/assets/rooms/${number}.png`,
      )
  })

  test("W pokoju bez wrogów: strzałki nie działają, dalej po kliknięciu powrotu", async ({
    page,
  }) => {
    await depart(page)
    await page.keyboard.press("ArrowRight")
    await expect(page.getByTestId("room-cleared")).toContainText(
      "W pokoju nie ma już wrogów",
    )
    const here = await node(page, "current").getAttribute("data-node")

    await page.keyboard.press("ArrowRight")
    await page.keyboard.press("Enter")
    await expect(page.getByTestId("dungeon-room")).toBeVisible()
    await expect(node(page, "current")).toHaveAttribute("data-node", here ?? "")

    await leave(page)
    await expect(page.getByRole("img", { name: "Mapa lochu" })).toBeVisible()
    await expect(selected(page)).toHaveCount(1)
    await page.keyboard.press("ArrowRight")
    await expect(node(page, "current")).toHaveAttribute("data-node", /^2-/)
  })

  test("Pokój zostaje po odświeżeniu; ten sam węzeł, ten sam pokój", async ({
    page,
  }) => {
    await depart(page)
    await page.keyboard.press("ArrowRight")
    const room = page.getByTestId("dungeon-room")
    await expect(room).toBeVisible()
    const number = await room.getAttribute("data-room")
    await page.waitForLoadState("networkidle")

    await page.reload()

    await expect(room).toBeVisible()
    await expect(room).toHaveAttribute("data-room", number ?? "")
    await leave(page)
    await page.waitForLoadState("networkidle")
    await page.reload()
    await expect(page.getByRole("img", { name: "Mapa lochu" })).toBeVisible()
    await expect(page.getByTestId("dungeon-room")).toHaveCount(0)
  })

  test("Koniec lochu: Wróć do miasta kończy wyprawę", async ({ page }) => {
    await depart(page)
    for (let i = 0; i < DUNGEON_LAYERS - 1; i++) {
      // w pokoju końcowym okna powrotu do miasta jeszcze nie ma
      await page.keyboard.press("ArrowRight")
      await expect(page.getByTestId("dungeon-room")).toBeVisible()
      await expect(page.getByTestId("dungeon-end")).toHaveCount(0)
      await leave(page)
    }
    await expect(page.getByTestId("dungeon-end")).toBeVisible()
    // okno na środku mapy, w poziomie i w pionie
    const area = await page.getByTestId("dungeon-area").boundingBox()
    const panel = await page.getByTestId("dungeon-end").boundingBox()
    if (!area || !panel) throw new Error("brak mapy albo okna")
    expect(
      Math.abs(panel.x + panel.width / 2 - (area.x + area.width / 2)),
    ).toBeLessThan(2)
    expect(
      Math.abs(panel.y + panel.height / 2 - (area.y + area.height / 2)),
    ).toBeLessThan(2)

    await page.getByTestId("dungeon-return").click()

    await expect(page).toHaveURL(/\/expedition$/)
    await expect(page.getByTestId("depart-button")).toBeVisible()

    // biała ramka: gracz dostał 3 artefakty za wyprawę
    const rewards = page.getByTestId("expedition-rewards")
    await expect(rewards).toBeVisible()
    await expect(rewards).toHaveAttribute("data-count", "3")
    await expect(page.getByTestId("expedition-rewards-text")).toHaveText(
      "Dostałeś 3 artefakty:",
    )
    await expect(page.getByTestId("expedition-reward-artifact")).toHaveCount(3)
    const border = await rewards.evaluate(
      (el) => getComputedStyle(el).borderTopColor,
    )
    expect(border).toBe("rgb(255, 255, 255)")
    // te same artefakty są na koncie gracza
    const ids = await page
      .getByTestId("expedition-reward-artifact")
      .evaluateAll((els) => els.map((e) => Number(e.dataset.artifact)).sort())
    const token = await page.evaluate(() =>
      localStorage.getItem("access_token"),
    )
    const owned: { definition: { id: number } }[] = await (
      await page.request.get(`${API}/game/artifacts`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    ).json()
    const ownedIds = owned.map((a) => a.definition.id)
    for (const id of ids) expect(ownedIds).toContain(id)

    // zostaje po odświeżeniu; Zamknij chowa na dobre
    await page.reload()
    await expect(rewards).toBeVisible()
    await page.getByTestId("expedition-rewards-close").click()
    await expect(rewards).toHaveCount(0)
    await page.reload()
    await expect(page.getByTestId("depart-button")).toBeVisible()
    await expect(rewards).toHaveCount(0)
  })

  test("Zawrócenie z wyprawy: bez okna z artefaktami", async ({ page }) => {
    await depart(page)
    await page.getByTestId("dungeon-retreat").click()
    await expect(page).toHaveURL(/\/expedition$/)
    await page.waitForTimeout(500)
    await expect(page.getByTestId("expedition-rewards")).toHaveCount(0)
  })

  test("Zawróć z lochu kończy wyprawę", async ({ page }) => {
    await depart(page)

    await page.getByTestId("dungeon-retreat").click()

    await expect(page).toHaveURL(/\/expedition$/)
    await expect(page.getByTestId("depart-button")).toBeVisible()
  })

  test("W trakcie wyprawy ekspedycja prowadzi z powrotem do lochu", async ({
    page,
  }) => {
    await depart(page)
    await page.goto("/expedition")

    await page.getByTestId("dungeon-link").click()

    await expect(page).toHaveURL(/\/dungeon$/)
    await expect(page.getByTestId("dungeon")).toBeVisible()
  })

  test("Loch bez wyprawy: odsyła do ekspedycji", async ({ page }) => {
    await page.goto("/dungeon")
    await expect(page.getByTestId("dungeon-none")).toBeVisible()
  })
})

test.describe("Widok lochu bez pasków", () => {
  // pokoje bez wrogów: testy chodzenia po mapie (walka: osobne testy)
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      ;(window as unknown as { __peacefulRooms: boolean }).__peacefulRooms =
        true
    })
  })
  test.use({ storageState: { cookies: [], origins: [] } })

  test("W lochu nie ma paska bohaterów ani lewego paska; po powrocie są", async ({
    page,
    request,
  }) => {
    const API = `${process.env.VITE_API_URL}/api/v1`
    const email = randomEmail()
    const password = randomPassword()
    await request.post(`${API}/users/signup`, {
      data: { email, password, birth_date: "1990-01-01" },
    })
    await logInUser(page, email, password)
    await page.goto("/expedition")
    await expect(page.getByTestId("hero-bar")).toBeVisible()
    await expect(page.locator("[data-sidebar=sidebar]").first()).toBeVisible()

    // bohater z paska na pole wyprawy, potem „Wyrusz”
    const hero = await page.getByTestId("hero").first().boundingBox()
    const slot = await page.getByTestId("arena-slot-0").boundingBox()
    if (!hero || !slot) throw new Error("brak bohatera albo pola")
    await page.mouse.move(hero.x + hero.width / 2, hero.y + hero.height / 2)
    await page.mouse.down()
    await page.mouse.move(slot.x + slot.width / 2, slot.y + slot.height / 2, {
      steps: 10,
    })
    await page.mouse.up()
    await expect(
      page.getByTestId("arena-slot-0").getByTestId("hero"),
    ).toBeVisible()
    await page.getByTestId("depart-button").click()
    await expect(page).toHaveURL(/\/dungeon$/)

    await expect(page.getByTestId("dungeon-node").first()).toBeVisible()
    await expect(page.getByTestId("hero-bar")).toHaveCount(0)
    await expect(page.locator("[data-sidebar=sidebar]")).toHaveCount(0)
    await expect(page.locator("[data-sidebar=trigger]")).toHaveCount(0)
    await expect(page.getByTestId("gold")).toBeVisible()

    // powrót z lochu: paski wracają
    await page.getByTestId("dungeon-retreat").click()
    await expect(page).toHaveURL(/\/expedition$/)
    await expect(page.getByTestId("hero-bar")).toBeVisible()
    await expect(page.locator("[data-sidebar=sidebar]").first()).toBeVisible()
  })
})

// --- celowanie (bez przeglądarki) ---------------------------------------------------

test.describe("Cele umiejętności", () => {
  const hero = (id: number) => ({ id, side: "hero" as const })
  const enemy = (id: number) => ({ id, side: "enemy" as const })

  test("siebie: tylko rzucający; sojusznik(cy): drużyna; wróg(owie): wrogowie", () => {
    expect(canTarget({ target: "self" }, 1, hero(1))).toBe(true)
    expect(canTarget({ target: "self" }, 1, hero(2))).toBe(false)
    expect(canTarget({ target: "self" }, 1, enemy(1))).toBe(false)
    for (const t of ["ally", "allies"]) {
      expect(canTarget({ target: t }, 1, hero(1))).toBe(true)
      expect(canTarget({ target: t }, 1, hero(2))).toBe(true)
      expect(canTarget({ target: t }, 1, enemy(3))).toBe(false)
    }
    for (const t of ["enemy", "enemies"]) {
      expect(canTarget({ target: t }, 1, enemy(3))).toBe(true)
      expect(canTarget({ target: t }, 1, hero(1))).toBe(false)
    }
    expect(canTarget({ target: "???" }, 1, hero(1))).toBe(false)
  })

  test("bierne umiejętności i opis celu", () => {
    expect(isPassive({ effects: "passive=1; shield=0.30" })).toBe(true)
    expect(isPassive({ effects: "heal=0.70" })).toBe(false)
    expect(targetLabel("allies", "Ala")).toBe("cała drużyna")
    expect(targetLabel("enemies", "Ork")).toBe("wszyscy wrogowie")
    expect(targetLabel("ally", "Ala")).toBe("Ala")
  })
})

// --- drużyna w pokoju walki ---------------------------------------------------------

test.describe("Drużyna w pokoju walki", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  const API = `${process.env.VITE_API_URL}/api/v1`

  type Hero = { id: number; name: string; class_id: number }
  // testy, w których wrogowie mają przeżyć kilka tur
  const TOUGH = ["Wróg atakujący bohatera"]
  type Skill = { id: number; name: string; target: string; effects: string }
  let team: Hero[] = []
  let auth: Record<string, string> = {}

  // Mag i Tank (startowi) oraz Uzdrowiciel (same umiejętności na
  // sojuszników) na polach 1-3 wyprawy; wyprawa trwa, drużyna w pokoju
  test.beforeEach(async ({ page, request }, testInfo) => {
    if (TOUGH.some((t) => testInfo.title.startsWith(t)))
      await page.addInitScript(() => {
        ;(window as unknown as { __toughEnemies: boolean }).__toughEnemies =
          true
      })
    const email = randomEmail()
    const password = randomPassword()
    await request.post(`${API}/users/signup`, {
      data: { email, password, birth_date: "1990-01-01" },
    })
    await logInUser(page, email, password)
    const token = await page.evaluate(() =>
      localStorage.getItem("access_token"),
    )
    auth = { Authorization: `Bearer ${token}` }
    let playerId = 0
    await expect
      .poll(async () => {
        const r = await request.get(`${API}/game/player`, { headers: auth })
        playerId = r.ok() ? (await r.json()).id : 0
        return playerId
      })
      .toBeGreaterThan(0)
    await request.post(`${API}/admin/game/players/${playerId}/characters`, {
      headers: await adminHeaders(),
      data: { list_type: "active", class_id: 2 },
    })
    team = await (
      await request.get(`${API}/game/lists/active`, { headers: auth })
    ).json()
    expect(team).toHaveLength(3)
    for (const [i, hero] of team.entries())
      await request.post(`${API}/game/characters/${hero.id}/move`, {
        headers: auth,
        data: { target_list: "expedition", position: i + 1 },
      })
    const started = await request.post(`${API}/game/expedition/start`, {
      headers: auth,
      data: { state: {} },
    })
    expect(started.ok()).toBe(true)
    await page.goto("/dungeon")
    await expect(page.getByTestId("dungeon-node").first()).toBeAttached()
    await page.keyboard.press("ArrowRight")
    await expect(page.getByTestId("dungeon-room")).toBeVisible()
  })

  const skillsOf = async (request: APIRequestContext, id: number) =>
    (
      await (
        await request.get(`${API}/game/characters/${id}`, { headers: auth })
      ).json()
    ).skills as Skill[]
  const figures = (page: Page) => page.getByTestId("room-hero")
  const figure = (page: Page, id: number) =>
    page.locator(`[data-testid="room-hero"][data-hero="${id}"]`)
  const panel = (page: Page) => page.getByTestId("room-hero-panel")
  const skill = (page: Page, id: number) =>
    page.locator(`[data-testid="room-skill"][data-skill="${id}"]`)

  test("Sylwetki drużyny z paskami; w ramce tylko karta wybranego bohatera", async ({
    page,
  }) => {
    await expect(figures(page)).toHaveCount(3)
    for (const [i, hero] of team.entries()) {
      const f = figures(page).nth(i)
      await expect(f).toHaveAttribute("data-hero", String(hero.id))
      await expect(f).toContainText(hero.name)
      await expect(f.getByTestId("hero-bar-zdrowie")).toContainText("100/100")
      await expect(f.getByTestId("hero-bar-psychika")).toBeVisible()
      // mana tylko u maga
      await expect(f.getByTestId("hero-bar-mana")).toHaveCount(
        hero.class_id === 4 ? 1 : 0,
      )
    }
    // ramka pod pokojem, z jedną kartą: domyślnie pierwszy bohater
    const stage = await page.getByTestId("room-stage").boundingBox()
    const frame = await page.getByTestId("room-frame").boundingBox()
    if (!stage || !frame) throw new Error("brak pokoju albo ramki")
    expect(frame.y).toBeGreaterThanOrEqual(stage.y + stage.height - 1)
    await expect(panel(page)).toHaveCount(1)
    await expect(panel(page)).toHaveAttribute("data-hero", String(team[0].id))
    await expect(figures(page).first()).toHaveAttribute("data-selected", "true")

    // kliknięcie innej sylwetki: jej karta
    await figure(page, team[2].id).click()
    await expect(panel(page)).toHaveCount(1)
    await expect(panel(page)).toHaveAttribute("data-hero", String(team[2].id))
    await expect(panel(page)).toContainText(team[2].name)
    // atak podstawowy i 4 umiejętności
    await expect(panel(page).getByTestId("room-skill")).toHaveCount(5)
    await expect(skill(page, 0)).toContainText("Atak")
    for (const label of [
      "Zdrowie",
      "Atak",
      "Celność",
      "Pancerz",
      "Szybkość",
      "Broń",
      "Pancerz",
      "Artefakt",
    ])
      await expect(panel(page).getByTestId("room-hero-stats")).toContainText(
        label,
      )
  })

  test("Kliknięta umiejętność świeci się; drugie kliknięcie albo Escape ją gasi", async ({
    page,
    request,
  }) => {
    const healer = team[2]
    const [first, second] = await skillsOf(request, healer.id)
    await figure(page, healer.id).click()

    await skill(page, first.id).click()
    await expect(skill(page, first.id)).toHaveAttribute("data-armed", "true")
    await expect(page.getByTestId("room-plan")).toContainText(
      `${first.name}: kliknij sojusznika`,
    )
    // inna umiejętność przejmuje podświetlenie
    await skill(page, second.id).click()
    await expect(skill(page, first.id)).not.toHaveAttribute("data-armed")
    await expect(skill(page, second.id)).toHaveAttribute("data-armed", "true")
    await skill(page, second.id).click()
    await expect(page.locator("[data-armed]")).toHaveCount(0)

    await skill(page, first.id).click()
    await page.keyboard.press("Escape")
    await expect(page.locator("[data-armed]")).toHaveCount(0)
    await expect(page.getByTestId("room-plan")).toHaveText(
      "Kliknij wroga (atak) albo wybierz umiejętność",
    )
  })

  test("Umiejętność na sojusznika: klik w postać od razu wykonuje ruch", async ({
    page,
    request,
  }) => {
    const healer = team[2]
    const target = team[0]
    const skills = await skillsOf(request, healer.id)
    // Uzdrowiciel: same umiejętności na sojuszników
    const heal =
      skills.find((s) => s.target === "ally" && !/evacuate/.test(s.effects)) ??
      skills[0]
    await figure(page, healer.id).click()
    await skill(page, heal.id).click()

    // wszyscy z drużyny to możliwe cele
    for (const hero of team)
      await expect(figure(page, hero.id)).toHaveAttribute("data-target", "true")

    await figure(page, target.id).click()

    // ruch od razu: wpis w dzienniku, uzdrowiciel już nie działa w tej turze
    await expect(page.getByTestId("room-log")).toContainText(
      `${healer.name}: ${heal.name}`,
    )
    await expect(figure(page, healer.id)).toHaveAttribute("data-acted", "true")
    await expect(page.locator("[data-armed]")).toHaveCount(0)
    // wybór przeszedł na bohatera, który jeszcze nie działał
    await expect(panel(page)).not.toHaveAttribute(
      "data-hero",
      String(healer.id),
    )
    await figure(page, healer.id).click()
    await expect(page.getByTestId("room-plan")).toHaveText(
      "Ruch wykonany w tej turze",
    )
    await expect(skill(page, heal.id)).toBeDisabled()
    await expect(skill(page, 0)).toContainText("ruch wykonany")
  })

  const enemies = (page: Page) => page.getByTestId("room-enemy")
  const living = (page: Page) =>
    page.locator('[data-testid="room-enemy"]:not([data-dead])')
  const room = (page: Page) => page.getByTestId("dungeon-room")

  /** Krótkie ruchy (bez czekania na dźwięk) w testach przebiegu walki. */
  const fastSteps = (page: Page) =>
    page.evaluate(() => {
      ;(window as unknown as { __stepMs: number }).__stepMs = 60
    })

  /** Ruch bohatera: wybór sylwetki i klik w żywego wroga (atak). */
  async function attack(page: Page, heroId: number) {
    await expect(room(page)).toHaveAttribute("data-fight", "active")
    await expect(page.locator("[data-active]")).toHaveCount(0)
    // dziennik pokazuje 8 ostatnich wpisów: liczymy wszystkie (data-count)
    const count = () =>
      page.evaluate(() =>
        Number(
          document
            .querySelector('[data-testid="room-log"]')
            ?.getAttribute("data-count") ?? 0,
        ),
      )
    const before = await count()
    await figure(page, heroId).click()
    await living(page).first().click()
    // ruch wykonany: nowy wpis w dzienniku (atak albo chybienie)
    await expect.poll(count).toBeGreaterThan(before)
  }

  /** Cała tura gracza: każdy żywy bohater atakuje. */
  async function playRound(page: Page) {
    await expect(room(page)).toHaveAttribute("data-fight", /active|won|lost/)
    for (const hero of team) {
      if ((await room(page).getAttribute("data-fight")) !== "active") return
      if ((await figure(page, hero.id).count()) === 0) continue
      if (
        (await page.getByTestId("room-phase").getAttribute("data-phase")) !==
        "heroes"
      )
        return
      await attack(page, hero.id)
    }
  }

  test("W pokoju są wrogowie; bez przycisku końca tury", async ({ page }) => {
    await expect(enemies(page).first()).toBeVisible()
    const count = await enemies(page).count()
    expect(count).toBeGreaterThanOrEqual(1)
    expect(count).toBeLessThanOrEqual(4)
    await expect(room(page)).toHaveAttribute("data-fight", "active")
    await expect(page.getByTestId("room-round")).toHaveText("Tura 1")
    await expect(page.getByTestId("room-return")).toHaveCount(0)
    await expect(page.getByTestId("room-end-turn")).toHaveCount(0)
    await expect(page.getByTestId("room-phase")).toHaveAttribute(
      "data-phase",
      "heroes",
    )
  })

  test("Klik we wroga: bohater od razu atakuje i nie działa drugi raz", async ({
    page,
  }) => {
    await expect(enemies(page).first()).toBeVisible()
    const hero = team[0]
    await figure(page, hero.id).click()
    await skill(page, 0).click()
    await expect(page.getByTestId("room-plan")).toContainText("kliknij wroga")
    const target = living(page).first()
    await expect(target).toHaveAttribute("data-target", "true")
    const name = (await target.locator("p.truncate").textContent()) ?? ""
    await target.click()
    await expect(page.getByTestId("room-log")).toContainText(
      new RegExp(`${hero.name}: Atak (→ ${name}|chybia \\(${name}\\))`),
    )
    await expect(figure(page, hero.id)).toHaveAttribute("data-acted", "true")
    // nadal tura gracza (inni bohaterowie jeszcze nie działali)
    await expect(page.getByTestId("room-phase")).toHaveAttribute(
      "data-phase",
      "heroes",
    )
    await expect(page.getByTestId("room-round")).toHaveText("Tura 1")
    // drugi ruch tego samego bohatera: odmowa
    await expect(page.locator("[data-active]")).toHaveCount(0)
    await figure(page, hero.id).click()
    await living(page).first().click()
    await expect(
      page.getByText(`${hero.name} wykonał już ruch w tej turze`),
    ).toBeVisible()
  })

  test("Po ruchu wszystkich bohaterów: wrogowie po kolei (złoto i czerwień)", async ({
    page,
    request,
  }) => {
    await expect(enemies(page).first()).toBeVisible()
    const start = (
      await (
        await request.get(`${API}/game/lists/expedition`, { headers: auth })
      ).json()
    ).reduce(
      (a: number, h: { health: number; psyche: number }) =>
        a + h.health + h.psyche,
      0,
    )
    expect(start).toBe(600)
    await fastSteps(page)
    for (const hero of team.slice(0, -1)) await attack(page, hero.id)
    // ruch wrogów jest wolny (podgląd podświetlenia)
    await page.evaluate(() => {
      ;(window as unknown as { __stepMs: number }).__stepMs = 4000
    })
    await attack(page, team[team.length - 1].id)
    if ((await room(page).getAttribute("data-fight")) !== "active") return
    await expect(page.getByTestId("room-phase")).toHaveAttribute(
      "data-phase",
      "enemies",
    )
    // w turze wrogów bohater nie może działać
    await expect(page.getByTestId("room-plan")).toHaveText("Ruch wrogów…")
    await expect(skill(page, 0)).toBeDisabled()
    await expect(skill(page, 0)).toContainText("ruch wrogów")
    // działający wróg na złoto (jeden naraz)
    await expect(
      page.locator('[data-testid="room-enemy"][data-active]'),
    ).toHaveCount(1)
    // po wszystkich wrogach: znowu ruch gracza, tura 2
    await fastSteps(page)
    await expect(page.getByTestId("room-round")).toHaveText("Tura 2", {
      timeout: 15_000,
    })
    await expect(page.getByTestId("room-phase")).toHaveAttribute(
      "data-phase",
      "heroes",
    )
    await expect(page.locator("[data-acted]")).toHaveCount(0)
  })

  test("Wróg atakujący bohatera: bohater na czerwono, obrażenia na serwerze", async ({
    page,
    request,
  }) => {
    // wrogowie wytrzymali (TOUGH w beforeEach): drużyna z podwójnymi
    // obrażeniami nie pokona ich, zanim zaatakują
    await expect(enemies(page).first()).toBeVisible()
    await fastSteps(page)
    const partyTotal = async () =>
      (
        await (
          await request.get(`${API}/game/lists/expedition`, { headers: auth })
        ).json()
      ).reduce(
        (a: number, h: { health: number; psyche: number }) =>
          a + h.health + h.psyche,
        0,
      )
    // do 4 tur: podświetlenie celu i obrażenia zapisane na serwerze
    // (wróg może chybić albo wzmocnić siebie)
    let hit = false
    let hurt = false
    for (let round = 0; round < 4 && !(hit && hurt); round++) {
      await playRound(page)
      if ((await room(page).getAttribute("data-fight")) !== "active") break
      await page.evaluate(() => {
        ;(window as unknown as { __stepMs: number }).__stepMs = 600
      })
      hit ||= await page
        .locator('[data-testid="room-hero"][data-hit]')
        .first()
        .waitFor({ timeout: 8000 })
        .then(() => true)
        .catch(() => false)
      await expect(page.getByTestId("room-phase"))
        .toHaveAttribute("data-phase", "heroes", { timeout: 15_000 })
        .catch(() => {})
      await fastSteps(page)
      await page.waitForLoadState("networkidle")
      hurt = (await partyTotal()) < 600
    }
    expect(hit).toBe(true)
    expect(hurt).toBe(true)
  })

  test("Po każdej wygranej walce mana maga się odnawia (+30)", async ({
    page,
    request,
  }) => {
    test.setTimeout(90_000)
    const mage = team.find((h) => h.class_id === 4)
    if (!mage) throw new Error("brak maga")
    const r = await request.patch(`${API}/admin/game/characters/${mage.id}`, {
      headers: await adminHeaders(),
      data: { mana: 20 },
    })
    expect(r.ok()).toBe(true)
    await expect(enemies(page).first()).toBeVisible()
    await fastSteps(page)
    const regen = page.waitForResponse((res) =>
      res.url().endsWith("/game/expedition/mana-regen"),
    )
    for (let round = 0; round < 15; round++) {
      const state = await room(page).getAttribute("data-fight")
      if (state === "won" || state === "lost") break
      await playRound(page)
      await expect(page.getByTestId("room-phase"))
        .toHaveAttribute("data-phase", "heroes", { timeout: 15_000 })
        .catch(() => {})
    }
    await expect(room(page)).toHaveAttribute("data-fight", "won")
    const regenerated: { character_id: number; mana: number }[] = await (
      await regen
    ).json()
    // zwykłe ataki nie zużywają many: 20 + 30
    expect(regenerated).toEqual([{ character_id: mage.id, mana: 50 }])
    const after = await (
      await request.get(`${API}/game/characters/${mage.id}`, { headers: auth })
    ).json()
    expect(after.character.mana).toBe(50)
    // drugi raz za tę samą walkę (odświeżenie) mana nie rośnie
    await page.reload()
    await expect(room(page)).toHaveAttribute("data-fight", "won")
    await page.waitForTimeout(1500)
    const again = await (
      await request.get(`${API}/game/characters/${mage.id}`, { headers: auth })
    ).json()
    expect(again.character.mana).toBe(50)
  })

  test("Walka zostaje po odświeżeniu (ci sami wrogowie, ta sama tura)", async ({
    page,
  }) => {
    await expect(enemies(page).first()).toBeVisible()
    await fastSteps(page)
    await playRound(page)
    await expect(page.getByTestId("room-round")).toHaveText("Tura 2", {
      timeout: 15_000,
    })
    await expect(page.getByTestId("room-phase")).toHaveAttribute(
      "data-phase",
      "heroes",
    )
    const ids = await enemies(page).evaluateAll((els) =>
      els.map((e) => `${e.dataset.enemyId}:${e.dataset.health}`),
    )
    await page.waitForLoadState("networkidle")
    await page.reload()
    await expect(page.getByTestId("room-round")).toHaveText("Tura 2")
    expect(
      await enemies(page).evaluateAll((els) =>
        els.map((e) => `${e.dataset.enemyId}:${e.dataset.health}`),
      ),
    ).toEqual(ids)
  })

  test("Umiejętność na wroga: bohaterowie nie są celem", async ({
    page,
    request,
  }) => {
    const mage = team.find((h) => h.class_id === 4)
    if (!mage) throw new Error("brak maga")
    const skills = await skillsOf(request, mage.id)
    const attack = skills.find(
      (s) => s.target === "enemy" || s.target === "enemies",
    )
    if (!attack) throw new Error("mag bez ataku")
    await figure(page, mage.id).click()
    await skill(page, attack.id).click()
    await expect(page.getByTestId("room-plan")).toContainText("kliknij wroga")

    for (const hero of team)
      await expect(figure(page, hero.id)).toHaveAttribute(
        "data-target",
        "false",
      )
    await figure(page, team[1].id).click()

    // bez celu: umiejętność nadal świeci, karta bez zmian
    await expect(skill(page, attack.id)).toHaveAttribute("data-armed", "true")
    await expect(panel(page)).toHaveAttribute("data-hero", String(mage.id))
    await expect(page.getByText(`${attack.name}: cel to`)).toBeVisible()
  })
})
