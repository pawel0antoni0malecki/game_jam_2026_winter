import { useSyncExternalStore } from "react"

// Bohater położony na kowadle w kuźni (id albo null). Stan tylko po stronie
// strony: bohater nie zmienia listy w grze (zostaje w drużynie), na czas
// pobytu w kuźni znika z paska. Po wyjściu z kuźni wraca na pasek.
let forgeHero: number | null = null
const listeners = new Set<() => void>()

export function setForgeHero(id: number | null) {
  if (forgeHero === id) return
  forgeHero = id
  for (const listener of listeners) listener()
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useForgeHero() {
  return useSyncExternalStore(subscribe, () => forgeHero)
}
