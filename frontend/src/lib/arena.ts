import type {
  ArenaLogPublic,
  ArenaMatchPublic,
  ArenaSkillPublic,
  ArenaUnitPublic,
} from "@/client"

// Arena: pomocnicze funkcje bez Reacta (do testów logiki).

/** Odpytywanie serwera o wersję stanu walki i kolejkę (ms). */
export const POLL_MS = 500

/**
 * Czy trzeba pobrać pełny stan: wersja u klienta mniejsza od wersji
 * serwera = klient ma stare dane (kto ma ile zdrowia, czyja tura...).
 */
export const isStale = (local: number | null, server: number) =>
  local === null || local < server

/** Bohater może teraz działać (żywy, bez ruchu w tej turze, nieogłuszony). */
export const canUnitAct = (u: ArenaUnitPublic) =>
  u.health > 0 && !u.acted && u.stunned <= 0

/** Umiejętność bierna (działa sama, nie do kliknięcia). */
export const isPassiveSkill = (s: ArenaSkillPublic) =>
  /(^|;)\s*passive\s*=/.test(s.effects)

/** Ile tur jeszcze się odnawia (0 = gotowa). */
export const skillCooldown = (u: ArenaUnitPublic, s: ArenaSkillPublic) =>
  u.cooldowns[String(s.id)] ?? 0

/** Koszt many umiejętności (0 = bez many). */
export function manaCost(s: ArenaSkillPublic): number {
  const m = s.effects.match(/mana_cost\s*=\s*([\d.]+)/)
  return m ? Number(m[1]) : 0
}

/** Czy umiejętność wymaga kliknięcia celu (jeden wróg albo sojusznik). */
export const needsTarget = (s: ArenaSkillPublic) =>
  s.target === "enemy" || s.target === "ally"

/**
 * Czy `target` jest dozwolonym celem umiejętności bohatera `actor`.
 * Prowokacja: pojedynczy atak musi trafić w prowokującego.
 */
export function canTargetUnit(
  s: ArenaSkillPublic,
  actor: ArenaUnitPublic,
  target: ArenaUnitPublic,
  units: ArenaUnitPublic[],
): boolean {
  if (target.health <= 0) return false
  if (s.target === "ally") return target.owner === actor.owner
  if (s.target !== "enemy" || target.owner === actor.owner) return false
  if (/ignore_taunt/.test(s.effects)) return true
  const taunting = units.find(
    (u) => u.owner === target.owner && u.health > 0 && u.taunt > 0,
  )
  return !taunting || taunting.uid === target.uid
}

/** Opis akcji z dziennika serwera: kto, czym, komu i za ile. */
export function describeEntry(
  e: ArenaLogPublic,
  units: ArenaUnitPublic[],
  you: number,
): string {
  const name = (uid?: string | null) =>
    units.find((u) => u.uid === uid)?.name ?? "?"
  if (e.type === "timeout")
    return e.player === you
      ? "Minął czas na ruch: przegrywasz walkę."
      : "Przeciwnik nie wykonał ruchu w 30 sekund."
  const hits = (e.targets ?? []).map((t) => {
    const who = name(t.uid)
    if (t.missed) return `chybia (${who})`
    const parts: string[] = []
    if (t.damage) parts.push(`${who} −${t.damage} zdrowia`)
    if (t.healed) parts.push(`${who} +${t.healed} zdrowia`)
    if (t.stunned) parts.push(`${who} ogłuszony`)
    if (t.knocked_out) parts.push(`${who} pokonany!`)
    return parts.join(", ") || who
  })
  if (e.type === "dot") return `Trucizna: ${hits.join("; ")}`
  return `${name(e.actor)}: ${e.skill} → ${hits.join("; ")}`
}

/** Wynik walki z perspektywy gracza. */
export function resultOf(m: ArenaMatchPublic) {
  const won = m.winner_id === m.you.player_id
  const gold = m.rewards[String(m.you.player_id)] ?? 0
  const reason =
    m.end_reason === "timeout"
      ? won
        ? "Przeciwnik nie wykonał ruchu w 30 sekund."
        : "Nie wykonałeś ruchu w 30 sekund."
      : won
        ? "Wszyscy bohaterowie przeciwnika powaleni."
        : "Wszyscy twoi bohaterowie powaleni."
  return { won, gold, reason }
}

/** Zegar tury: pełne sekundy do końca (0-30). */
export const clockText = (msLeft: number) =>
  String(Math.max(0, Math.ceil(msLeft / 1000)))
