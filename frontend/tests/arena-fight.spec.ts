import {
  type Browser,
  type BrowserContext,
  expect,
  type Page,
  test,
} from "@playwright/test"

import type {
  ArenaLogPublic,
  ArenaMatchPublic,
  ArenaUnitPublic,
} from "../src/client"
import {
  canTargetUnit,
  clockText,
  describeEntry,
  isStale,
  resultOf,
} from "../src/lib/arena"
import { adminHeaders } from "./utils/cleanup"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// Arena: walka dwóch graczy. Kolejka jest wspólna dla całej gry, więc testy
// z kolejką idą po kolei (inaczej gracze z różnych testów trafialiby na
// siebie).
test.describe.configure({ mode: "serial" })
test.use({ storageState: { cookies: [], origins: [] } })

const API = `${process.env.VITE_API_URL}/api/v1`
const BERSERK = 5
const TANK = 1

interface Gamer {
  context: BrowserContext
  page: Page
  token: string
  id: number
  nick: string
}

const auth = (g: Gamer) => ({ Authorization: `Bearer ${g.token}` })

/** Nowy gracz w osobnej przeglądarce, z bohaterami na arenie. */
async function gamer(browser: Browser, classes: number[]): Promise<Gamer> {
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()
  // krótkie ruchy (bez czekania na dźwięk)
  await page.addInitScript(() => {
    ;(window as unknown as { __stepMs: number }).__stepMs = 50
  })
  const email = randomEmail()
  const password = randomPassword()
  await page.request.post(`${API}/users/signup`, {
    data: { email, password, birth_date: "1990-01-01" },
  })
  await logInUser(page, email, password)
  const token =
    (await page.evaluate(() => localStorage.getItem("access_token"))) ?? ""
  const headers = { Authorization: `Bearer ${token}` }
  let player = { id: 0, nick: "" }
  await expect
    .poll(async () => {
      const r = await page.request.get(`${API}/game/player`, { headers })
      player = r.ok() ? await r.json() : player
      return player.id
    })
    .toBeGreaterThan(0)
  const admin = await adminHeaders()
  for (const list of ["active", "expedition"]) {
    const heroes = await (
      await page.request.get(`${API}/game/lists/${list}`, { headers })
    ).json()
    for (const h of heroes)
      await page.request.delete(`${API}/admin/game/characters/${h.id}`, {
        headers: admin,
      })
  }
  for (const class_id of classes) {
    const r = await page.request.post(
      `${API}/admin/game/players/${player.id}/characters`,
      { headers: admin, data: { list_type: "expedition", class_id } },
    )
    expect(r.ok()).toBe(true)
  }
  return { context, page, token, id: player.id, nick: player.nick }
}

async function gold(g: Gamer): Promise<number> {
  return (
    await (
      await g.page.request.get(`${API}/game/player`, { headers: auth(g) })
    ).json()
  ).gold
}

/** Arena z drużyną wczytaną z serwera. */
async function openArena(g: Gamer) {
  await g.page.goto("/arena")
  await expect(
    g.page.getByTestId("arena-slot-0").getByTestId("hero"),
  ).toBeVisible()
}

/** Pierwszy czeka w kolejce, drugi dołącza: walka. */
async function matchUp(a: Gamer, b: Gamer) {
  await openArena(a)
  await a.page.getByTestId("fight-button").click()
  await expect(a.page.getByTestId("arena-waiting")).toBeVisible()
  await openArena(b)
  await b.page.getByTestId("fight-button").click()
  for (const g of [a, b])
    await expect(g.page.getByTestId("arena-fight")).toHaveAttribute(
      "data-state",
      "active",
    )
}

const units = (g: Gamer, side: "mine" | "theirs") =>
  g.page.getByTestId(`arena-${side}`).getByTestId("arena-unit")

/** Atak pierwszego wroga: klika, aż serwer dopisze ruch do dziennika
 * (w trakcie podświetlenia poprzedniego ruchu kliknięcie nic nie robi). */
async function attack(g: Gamer) {
  const log = g.page.getByTestId("arena-log").locator("li")
  const before = await log.count()
  await expect(async () => {
    await units(g, "theirs").first().click()
    await expect(log).toHaveCount(before + 1, { timeout: 500 })
  }).toPass({ timeout: 5000 })
}

let players: Gamer[] = []
test.afterEach(async () => {
  for (const g of players) await g.context.close()
  players = []
})

test("Kolejka: Walcz, Szukam przeciwnika i Anuluj", async ({ browser }) => {
  const a = await gamer(browser, [TANK])
  players = [a]
  await openArena(a)
  await a.page.getByTestId("fight-button").click()
  await expect(a.page.getByTestId("arena-waiting")).toContainText(
    "Szukam przeciwnika",
  )
  await expect
    .poll(
      async () =>
        (
          await (
            await a.page.request.get(`${API}/game/arena`, { headers: auth(a) })
          ).json()
        ).status,
    )
    .toBe("waiting")
  await a.page.getByTestId("arena-cancel").click()
  await expect(a.page.getByTestId("fight-button")).toBeVisible()
  const status = await (
    await a.page.request.get(`${API}/game/arena`, { headers: auth(a) })
  ).json()
  expect(status.status).toBe("idle")
})

test("Dwóch graczy: tura na zmianę, serwer liczy, drugi widzi zmianę", async ({
  browser,
}) => {
  const a = await gamer(browser, [BERSERK, TANK])
  const b = await gamer(browser, [BERSERK, TANK])
  players = [a, b]
  await matchUp(a, b)

  // każdy widzi siebie i przeciwnika (bez porównywania siły drużyn)
  await expect(a.page.getByTestId("arena-opponent")).toHaveText(b.nick)
  await expect(b.page.getByTestId("arena-opponent")).toHaveText(a.nick)
  await expect(units(a, "mine")).toHaveCount(2)
  await expect(units(a, "theirs")).toHaveCount(2)
  // na arenie pełne zdrowie
  for (const h of await units(a, "theirs").all())
    await expect(h).toHaveAttribute("data-health", "100")

  // pierwszy w kolejce zaczyna: zegar tylko u niego
  await expect(a.page.getByTestId("arena-fight")).toHaveAttribute(
    "data-turn",
    "you",
  )
  const clock = a.page.getByTestId("arena-clock")
  await expect(clock).toBeVisible()
  const seconds = Number(await clock.getAttribute("data-seconds"))
  expect(seconds).toBeGreaterThan(20)
  expect(seconds).toBeLessThanOrEqual(30)
  await expect(b.page.getByTestId("arena-clock")).toHaveCount(0)
  await expect(b.page.getByTestId("arena-turn")).toHaveText("Ruch przeciwnika…")

  // A atakuje jednym bohaterem: od razu tura B
  const versionB = Number(
    await b.page.getByTestId("arena-fight").getAttribute("data-version"),
  )
  await attack(a)
  await expect(a.page.getByTestId("arena-fight")).toHaveAttribute(
    "data-turn",
    "opponent",
  )
  // B dostaje nowy stan w ciągu ~0,5 s (wersja serwera wyższa niż jego)
  await expect(b.page.getByTestId("arena-fight")).toHaveAttribute(
    "data-turn",
    "you",
    { timeout: 3000 },
  )
  expect(
    Number(
      await b.page.getByTestId("arena-fight").getAttribute("data-version"),
    ),
  ).toBeGreaterThan(versionB)
  const lineA = await a.page
    .getByTestId("arena-log")
    .locator("li")
    .textContent()
  await expect(b.page.getByTestId("arena-log").locator("li")).toHaveText([
    lineA ?? "",
  ])
  // A nie może się ruszyć w turze przeciwnika
  await expect(a.page.getByTestId("arena-clock")).toHaveCount(0)

  // B, potem A drugim bohaterem, potem B: nowa tura
  await attack(b)
  await expect(a.page.getByTestId("arena-fight")).toHaveAttribute(
    "data-turn",
    "you",
    { timeout: 3000 },
  )
  await expect(a.page.getByTestId("arena-round")).toHaveText("Tura 1")
  await attack(a)
  await expect(b.page.getByTestId("arena-fight")).toHaveAttribute(
    "data-turn",
    "you",
    { timeout: 3000 },
  )
  await attack(b)
  await expect(a.page.getByTestId("arena-round")).toHaveText("Tura 2", {
    timeout: 3000,
  })
  await expect(a.page.getByTestId("arena-log").locator("li")).toHaveCount(4)

  // stan z serwera taki sam u obu
  const state = async (g: Gamer) =>
    Object.fromEntries(
      await g.page
        .getByTestId("arena-unit")
        .evaluateAll((els) =>
          els.map((e) => [e.dataset.uid, Number(e.dataset.health)]),
        ),
    )
  await expect.poll(() => state(b)).toEqual(await state(a))
})

test("Brak ruchu przez 30 s: przegrana bez złota, przeciwnik +4000", async ({
  browser,
}) => {
  test.setTimeout(120_000)
  const a = await gamer(browser, [TANK])
  const b = await gamer(browser, [TANK])
  players = [a, b]
  const [goldA, goldB] = [await gold(a), await gold(b)]
  await matchUp(a, b)
  // A nie robi ruchu
  for (const g of [a, b])
    await expect(g.page.getByTestId("arena-result")).toBeVisible({
      timeout: 40_000,
    })
  await expect(a.page.getByTestId("arena-result")).toHaveAttribute(
    "data-won",
    "false",
  )
  await expect(a.page.getByTestId("arena-gold")).toHaveAttribute(
    "data-gold",
    "0",
  )
  await expect(b.page.getByTestId("arena-result")).toHaveAttribute(
    "data-won",
    "true",
  )
  await expect(b.page.getByTestId("arena-gold")).toHaveText("+4000 złota")
  expect(await gold(a)).toBe(goldA)
  expect(await gold(b)).toBe(goldB + 4000)
  // bohaterowie wracają do drużyny w pełni zdrowi (w bazie bez zmian)
  const heroes = await (
    await a.page.request.get(`${API}/game/lists/expedition`, {
      headers: auth(a),
    })
  ).json()
  expect(heroes.map((h: { health: number }) => h.health)).toEqual([100])
  await b.page.getByTestId("arena-close").click()
  await expect(b.page.getByTestId("arena-fight")).toHaveCount(0)
  await expect(b.page.getByTestId("fight-button")).toBeVisible()
})

test.describe("Arena: logika klienta", () => {
  const unit = (over: Partial<ArenaUnitPublic>): ArenaUnitPublic => ({
    uid: "1-1",
    owner: 1,
    character_id: 1,
    name: "A",
    class_id: 1,
    class_name: "Tank",
    avatar: 1,
    level: 1,
    health: 100,
    psyche: 100,
    mana: null,
    armor: 85,
    acted: false,
    stunned: 0,
    taunt: 0,
    cooldowns: {},
    skills: [],
    ...over,
  })
  const attack = {
    id: 0,
    name: "Atak",
    description: "",
    target: "enemy",
    power: 1,
    duration: 0,
    cooldown: 0,
    effects: "",
  }

  test("Stare dane: wersja klienta mniejsza od serwera", () => {
    expect(isStale(null, 1)).toBe(true)
    expect(isStale(3, 4)).toBe(true)
    expect(isStale(4, 4)).toBe(false)
    expect(isStale(5, 4)).toBe(false)
  })

  test("Zegar: pełne sekundy, bez wartości ujemnych", () => {
    expect(clockText(30_000)).toBe("30")
    expect(clockText(29_100)).toBe("30")
    expect(clockText(900)).toBe("1")
    expect(clockText(-5)).toBe("0")
  })

  test("Cele: tylko żywi wrogowie, prowokacja wymusza cel", () => {
    const me = unit({})
    const foe = unit({ uid: "2-1", owner: 2 })
    const taunter = unit({ uid: "2-2", owner: 2, taunt: 1 })
    const down = unit({ uid: "2-3", owner: 2, health: 0 })
    const all = [me, foe, down]
    expect(canTargetUnit(attack, me, foe, all)).toBe(true)
    expect(canTargetUnit(attack, me, down, all)).toBe(false)
    expect(canTargetUnit(attack, me, me, all)).toBe(false)
    const taunted = [me, foe, taunter]
    expect(canTargetUnit(attack, me, foe, taunted)).toBe(false)
    expect(canTargetUnit(attack, me, taunter, taunted)).toBe(true)
    const pierce = { ...attack, effects: "ignore_taunt=1" }
    expect(canTargetUnit(pierce, me, foe, taunted)).toBe(true)
    const heal = { ...attack, target: "ally" }
    expect(canTargetUnit(heal, me, me, all)).toBe(true)
    expect(canTargetUnit(heal, me, foe, all)).toBe(false)
  })

  test("Dziennik: kto komu ile zadał", () => {
    const us = [
      unit({ name: "Borys" }),
      unit({ uid: "2-1", owner: 2, name: "Ziemowit" }),
    ]
    const e: ArenaLogPublic = {
      seq: 1,
      round: 1,
      type: "action",
      player: 1,
      actor: "1-1",
      skill_id: 0,
      skill: "Atak",
      targets: [{ uid: "2-1", damage: 12, knocked_out: true }],
    }
    expect(describeEntry(e, us, 1)).toBe(
      "Borys: Atak → Ziemowit −12 zdrowia, Ziemowit pokonany!",
    )
    expect(
      describeEntry({ ...e, targets: [{ uid: "2-1", missed: true }] }, us, 1),
    ).toBe("Borys: Atak → chybia (Ziemowit)")
    expect(
      describeEntry({ seq: 2, round: 1, type: "timeout", player: 1 }, us, 1),
    ).toBe("Minął czas na ruch: przegrywasz walkę.")
  })

  test("Wynik: złoto i powód", () => {
    const m = {
      winner_id: 2,
      end_reason: "timeout",
      you: { player_id: 2, nick: "B", avatar: 1 },
      rewards: { "1": 0, "2": 4000 },
    } as unknown as ArenaMatchPublic
    expect(resultOf(m)).toEqual({
      won: true,
      gold: 4000,
      reason: "Przeciwnik nie wykonał ruchu w 30 sekund.",
    })
    const lost = {
      ...m,
      winner_id: 1,
      end_reason: "knockout",
      rewards: { "2": 1000 },
    }
    expect(resultOf(lost as ArenaMatchPublic)).toEqual({
      won: false,
      gold: 1000,
      reason: "Wszyscy twoi bohaterowie powaleni.",
    })
  })
})
