import { expect, test } from "@playwright/test"

import { describeEffects, isDescribed, parseEffects } from "../src/lib/effects"
import { adminHeaders } from "./utils/cleanup"

// Opisy działania artefaktów (dymek w ekwipunku): dla każdego z 12 artefaktów
// z bazy, bez nieznanych efektów.
const API = `${process.env.VITE_API_URL}/api/v1`

const EXPECTED: Record<number, string[]> = {
  1: ["▲ Obrona +8"],
  2: ["▲ Celność +8"],
  3: ["▲ Zadawane obrażenia +15%", "▼ Otrzymywane obrażenia +10%"],
  4: ["▲ Psychika +8 po każdej walce"],
  5: ["▲ Utrata psychiki −30%"],
  6: ["▲ Zdrowie +5 po każdej walce"],
  7: ["▲ Szybkość +2"],
  8: ["▲ Zadawane obrażenia +25%", "▼ Psychika −5 po każdej walce"],
  9: ["▲ Odbija 10% otrzymanych obrażeń"],
  10: ["▲ Złoto z walk dla całej drużyny +10%"],
  11: ["▲ Doświadczenie +10%"],
  12: ["▲ Raz na walkę ratuje przed śmiercią: zostaje 1 pkt zdrowia"],
}

const shown = (effects: string) =>
  describeEffects(effects).map((l) => `${l.harmful ? "▼" : "▲"} ${l.text}`)

test("Każdy artefakt z bazy ma opis działania", async ({ request }) => {
  const r = await request.get(`${API}/game/catalog/artifacts`, {
    headers: await adminHeaders(),
  })
  const catalog = (await r.json()) as { id: number; effects: string }[]
  expect(catalog).toHaveLength(12)

  for (const { id, effects } of catalog) {
    // żaden efekt bez tłumaczenia (nowy efekt w bazie zatrzyma ten test)
    expect(
      Object.keys(parseEffects(effects)).filter((k) => !isDescribed(k)),
    ).toEqual([])
    expect(shown(effects), `artefakt ${id}`).toEqual(EXPECTED[id])
  }
})

test("Efekty: znaki, procenty i szkodliwość", () => {
  expect(shown("defense_bonus=-3")).toEqual(["▼ Obrona −3"])
  expect(shown("damage_dealt_mult=0.90")).toEqual(["▼ Zadawane obrażenia −10%"])
  expect(shown("damage_taken_mult=0.80")).toEqual([
    "▲ Otrzymywane obrażenia −20%",
  ])
  expect(shown("min_health=1")).toEqual([
    "▲ Ratuje przed śmiercią: zostaje 1 pkt zdrowia",
  ])
  expect(shown("")).toEqual([])
  expect(shown("nowy_efekt=3")).toEqual(["▲ nowy_efekt: 3"])
})
