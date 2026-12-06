import { useSyncExternalStore } from "react"

// Powitanie przy pierwszym logowaniu do gry (okno z artefaktem na start).
// Zapamiętane w sessionStorage: zostaje po odświeżeniu strony, dopóki
// gracz go nie zamknie.
const KEY = "welcome-pending"
const listeners = new Set<() => void>()

const read = () => {
  try {
    return sessionStorage.getItem(KEY) === "1"
  } catch {
    return false
  }
}

function set(value: boolean) {
  try {
    if (value) sessionStorage.setItem(KEY, "1")
    else sessionStorage.removeItem(KEY)
  } catch {
    // bez sessionStorage: tylko do końca tej strony
  }
  for (const listener of listeners) listener()
}

/** Nowy profil gry: pokaż powitanie. W przeglądarce testów tylko, gdy test
 * go chce (window.__forceWelcome): inaczej zasłaniałoby ekran w każdym
 * teście z nowym kontem. */
export function showWelcome() {
  const w = window as unknown as { __forceWelcome?: boolean }
  if (navigator.webdriver && !w.__forceWelcome) return
  set(true)
}
/** Gracz zamknął powitanie. */
export const closeWelcome = () => set(false)

export function useWelcomePending(): boolean {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  }, read)
}
