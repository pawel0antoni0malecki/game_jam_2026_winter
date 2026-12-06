import { useSyncExternalStore } from "react"

import type { ExpeditionEndPublic } from "@/client"

// Nagrody z udanej wyprawy do pokazania w oknie (ExpeditionRewards).
// Zapamiętane w sessionStorage: okno zostaje po odświeżeniu strony, dopóki
// gracz go nie zamknie.
const KEY = "expedition-rewards"
const listeners = new Set<() => void>()

/** To, co pokazuje okno: artefakty i przedmioty ze skrzyni. */
export interface ShownRewards {
  artifacts: number[] // id definicji artefaktów
  chest: string[] // nazwy przedmiotów ze skrzyni
  playerLevelUps: number
}

let cache: { raw: string | null; value: ShownRewards | null } = {
  raw: null,
  value: null,
}

function read(): ShownRewards | null {
  let raw: string | null = null
  try {
    raw = sessionStorage.getItem(KEY)
  } catch {
    raw = null
  }
  if (raw !== cache.raw) {
    let value: ShownRewards | null = null
    try {
      value = raw ? (JSON.parse(raw) as ShownRewards) : null
    } catch {
      value = null
    }
    cache = { raw, value }
  }
  return cache.value
}

function write(value: ShownRewards | null) {
  try {
    if (value) sessionStorage.setItem(KEY, JSON.stringify(value))
    else sessionStorage.removeItem(KEY)
  } catch {
    // bez sessionStorage: okno do końca tej strony nie wróci po odświeżeniu
    cache = { raw: value ? JSON.stringify(value) : null, value }
  }
  for (const listener of listeners) listener()
}

/** Koniec udanej wyprawy: pokaż zdobyte artefakty. */
export function showExpeditionRewards(end: ExpeditionEndPublic) {
  write({
    artifacts: end.artifacts.map((a) => a.definition_id),
    chest: end.chest_items.map((i) => i.name),
    playerLevelUps: end.player_level_ups,
  })
}

export const closeExpeditionRewards = () => write(null)

export function useExpeditionRewards(): ShownRewards | null {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  }, read)
}
