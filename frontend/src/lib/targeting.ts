// Celowanie umiejętnościami w pokoju walki: na kogo działa umiejętność
// (pole target ze słownika umiejętności).

/** Strona postaci w pokoju: drużyna gracza albo wrogowie. */
export type Side = "hero" | "enemy"

/** Czy umiejętność bohatera `caster` może działać na postać `target`. */
export function canTarget(
  skill: { target: string },
  caster: number,
  target: { id: number; side: Side },
): boolean {
  switch (skill.target) {
    case "self":
      return target.side === "hero" && target.id === caster
    case "ally":
    case "allies":
      return target.side === "hero"
    case "enemy":
    case "enemies":
      return target.side === "enemy"
    default:
      return false
  }
}

/** Umiejętność bierna (działa sama, nie wybiera się jej). */
export const isPassive = (skill: { effects: string }) =>
  /(^|;\s*)passive=1/.test(skill.effects)

/** Opis celu akcji: grupowe umiejętności działają na całą stronę. */
export function targetLabel(target: string, name: string): string {
  if (target === "allies") return "cała drużyna"
  if (target === "enemies") return "wszyscy wrogowie"
  return name
}
