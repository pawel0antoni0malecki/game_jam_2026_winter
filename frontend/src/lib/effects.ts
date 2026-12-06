// Efekty artefaktów z bazy (np. "damage_dealt_mult=1.15; damage_taken_mult=1.10")
// zamienione na zdania dla gracza. Znaczenie kluczy zgodne z backendem:
// app/sqlmodule/rules.py (character_combat_stats), helpers.py (change_stats)
// i expedition.py (nagrody po walce). Bez importów aliasów (@/), żeby testy
// Playwright mogły użyć tego pliku bezpośrednio.

export interface EffectLine {
  text: string
  // true: efekt szkodzi postaci (pokazywany na czerwono)
  harmful: boolean
}

/** "a=1; b=+2" -> { a: 1, b: 2 } (wartości nieliczbowe zostają tekstem). */
export function parseEffects(text: string): Record<string, number | string> {
  const effects: Record<string, number | string> = {}
  for (const part of text.split(";")) {
    const [key, raw] = part.split("=").map((s) => s.trim())
    if (!key || raw === undefined) continue
    const value = Number(raw)
    effects[key] = Number.isNaN(value) ? raw : value
  }
  return effects
}

// liczba ze znakiem: +8, −5 (typograficzny minus)
const signed = (n: number) => (n < 0 ? `−${Math.abs(n)}` : `+${n}`)
// mnożnik jako zmiana procentowa: 1.15 -> +15%, 0.70 -> −30%
const percent = (mult: number) => `${signed(Math.round((mult - 1) * 100))}%`

type Describe = (value: number) => EffectLine

// klucz -> opis; harmful liczony z wartości (np. ujemny bonus też szkodzi)
const DESCRIPTIONS: Record<string, Describe> = {
  defense_bonus: (v) => ({ text: `Obrona ${signed(v)}`, harmful: v < 0 }),
  accuracy_bonus: (v) => ({ text: `Celność ${signed(v)}`, harmful: v < 0 }),
  speed_bonus: (v) => ({ text: `Szybkość ${signed(v)}`, harmful: v < 0 }),
  damage_dealt_mult: (v) => ({
    text: `Zadawane obrażenia ${percent(v)}`,
    harmful: v < 1,
  }),
  damage_taken_mult: (v) => ({
    text: `Otrzymywane obrażenia ${percent(v)}`,
    harmful: v > 1,
  }),
  psyche_loss_mult: (v) => ({
    text: `Utrata psychiki ${percent(v)}`,
    harmful: v > 1,
  }),
  psyche_per_fight: (v) => ({
    text: `Psychika ${signed(v)} po każdej walce`,
    harmful: v < 0,
  }),
  health_per_fight: (v) => ({
    text: `Zdrowie ${signed(v)} po każdej walce`,
    harmful: v < 0,
  }),
  reflect_damage: (v) => ({
    text: `Odbija ${Math.round(v * 100)}% otrzymanych obrażeń`,
    harmful: v < 0,
  }),
  party_gold_mult: (v) => ({
    text: `Złoto z walk dla całej drużyny ${percent(v)}`,
    harmful: v < 1,
  }),
  xp_mult: (v) => ({ text: `Doświadczenie ${percent(v)}`, harmful: v < 1 }),
}

/** Opisy efektów artefaktu, w kolejności z bazy. */
export function describeEffects(text: string): EffectLine[] {
  const effects = parseEffects(text)
  const lines: EffectLine[] = []
  for (const [key, value] of Object.entries(effects)) {
    if (key === "once_per_fight") continue // część opisu min_health
    if (key === "min_health") {
      const once = effects.once_per_fight ? "Raz na walkę r" : "R"
      lines.push({
        text: `${once}atuje przed śmiercią: zostaje ${value} pkt zdrowia`,
        harmful: false,
      })
      continue
    }
    lines.push(
      key in DESCRIPTIONS && typeof value === "number"
        ? DESCRIPTIONS[key](value)
        : { text: `${key}: ${value}`, harmful: false }, // nieznany efekt
    )
  }
  return lines
}

/** Czy wszystkie klucze efektów mają opis (do testów danych gry). */
export const isDescribed = (key: string) =>
  key in DESCRIPTIONS || key === "min_health" || key === "once_per_fight"
