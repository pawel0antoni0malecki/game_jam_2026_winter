// Walka w pokoju lochu, liczona w przeglądarce (2.18: przeciwników nie ma
// w bazie). Serwer dostaje tylko wyniki: zmiany zdrowia, psychiki i many
// bohaterów (POST /characters/{id}/stats) i nagrody (POST /expedition/fights).
//
// Tura: każdy bohater wykonuje zaplanowaną akcję (bez planu: atak
// podstawowy), każdy przeciwnik wybiera akcję sam (enemyAction: prosta
// sztuczna inteligencja). Kolejność według szybkości, przy remisie
// bohaterowie pierwsi.

import { random } from "./dungeon"

// --- dane -------------------------------------------------------------------------

/** Umiejętność (bohatera albo przeciwnika): pola jak w API. */
export interface SkillDef {
  id: number
  name: string
  target: string
  power: number
  duration: number
  cooldown: number
  effects: string
}

/** Przeciwnik z katalogu (GET /game/catalog/enemies). */
export interface EnemyDef {
  id: number
  name: string
  level: number
  enemy_class: string
  is_boss: boolean
  slots: number
  health: number
  attack: number
  accuracy: number
  defense: number
  speed: number
  base_xp: number
  gold_min: number
  gold_max: number
  skills: SkillDef[]
}

/** Bohater w walce: stan z serwera i statystyki bojowe (combat-stats). */
export interface HeroUnit {
  id: number
  name: string
  classId?: number
  health: number
  psyche: number
  mana: number | null
  attack: number
  accuracy: number
  defense: number
  speed: number
  damageDealt: number
  damageTaken: number
  skills: SkillDef[]
}

/** Efekt trwający kilka tur. */
interface Timed {
  value: number
  turns: number
}

/** Stan postaci w walce (bohater albo przeciwnik). */
interface Status {
  cooldowns: Record<number, number>
  stunned: number
  taunt: number
  dots: Timed[] // obrażenia na koniec tury
  hots: Timed[] // leczenie na koniec tury
  defenseBonus: Timed[] // + obrona (ujemna: rozcięty pancerz)
  damageMult: Timed[] // mnożnik zadawanych obrażeń
  takenMult: Timed[] // mnożnik otrzymywanych obrażeń
  lifesteal: Timed[]
}

export interface EnemyUnit {
  uid: string
  defId: number
  name: string
  enemyClass: string
  isBoss: boolean
  slots: number
  maxHealth: number
  health: number
  attack: number
  accuracy: number
  defense: number
  speed: number
  status: Status
}

/** Walka zapisana w stanie wyprawy (przeżywa odświeżenie strony). */
export interface FightState {
  node: string
  seed: number
  round: number
  enemies: EnemyUnit[]
  heroes: Record<number, Status>
  log: string[]
  result: "won" | "lost" | null
  rewarded: boolean
  // ruch gracza (bohaterowie po kolei, w dowolnej kolejności), potem ruch
  // wrogów jeden po drugim (kolejka według szybkości)
  phase?: "heroes" | "enemies"
  acted?: number[] // bohaterowie, którzy w tej turze już działali
  queue?: string[] // wrogowie, którzy jeszcze nie działali
  // zdrowie, psychika i mana bohaterów w walce (serwer dostaje zmiany po
  // każdym ruchu, ale walka liczy dalej od razu z tych wartości)
  vitals?: Record<number, Vitals>
}

export interface Vitals {
  health: number
  psyche: number
  mana: number | null
}

/** Zaplanowana akcja bohatera: umiejętność (null: atak podstawowy) i cel. */
export interface HeroPlan {
  skillId: number | null
  target: string | number | null // uid przeciwnika albo id bohatera
}

/** Atak podstawowy (każdy ma, bez odnowienia). */
export const BASIC_ATTACK: SkillDef = {
  id: 0,
  name: "Atak",
  target: "enemy",
  power: 1,
  duration: 0,
  cooldown: 0,
  effects: "",
}

// --- pomocnicze -------------------------------------------------------------------

export function parseEffects(text: string): Record<string, number> {
  const out: Record<string, number> = {}
  for (const part of text.split(";")) {
    const [k, v] = part.split("=").map((s) => s.trim())
    if (k) out[k] = Number(v ?? 1)
  }
  return out
}

const newStatus = (): Status => ({
  cooldowns: {},
  stunned: 0,
  taunt: 0,
  dots: [],
  hots: [],
  defenseBonus: [],
  damageMult: [],
  takenMult: [],
  lifesteal: [],
})

const sum = (list: Timed[]) => list.reduce((a, t) => a + t.value, 0)
const product = (list: Timed[]) => list.reduce((a, t) => a * t.value, 1)
const MAX_DEFENSE = 75
/** Mnożnik obrażeń, które bohaterowie gracza zadają potworom (ciosy i
 * trucizny). Arena (gracz kontra gracz) liczy bez niego. */
export const HERO_DAMAGE_MULT = 2
/** Ile psychiki bohater traci za każdy punkt utraconego zdrowia (20%). */
export const PSYCHE_PER_HEALTH = 0.2
/** Utrata psychiki z utraty zdrowia: 50 zdrowia = 10 psychiki. */
export const psycheFromHealth = (health: number) =>
  Math.round(Math.max(0, health) * PSYCHE_PER_HEALTH)
// redukcja obrażeń bohaterów przez pancerz (procent)
const MAX_HERO_ARMOR = 95
/** Redukcja obrażeń pancerzem na start: Tank 85%, Berserk 20%, reszta 50%. */
export const HERO_BASE_ARMOR: Record<number, number> = { 1: 85, 5: 20 }
export const DEFAULT_HERO_ARMOR = 50

/**
 * Redukcja obrażeń bohatera przez pancerz (%): wartość klasy na start
 * plus to, co dają ulepszony pancerz i artefakty (obrona ponad bazową
 * obronę klasy), najwyżej 95%.
 */
export function heroArmor(
  classId: number,
  defense: number,
  classDefense: number,
): number {
  const base = HERO_BASE_ARMOR[classId] ?? DEFAULT_HERO_ARMOR
  return Math.min(MAX_HERO_ARMOR, base + Math.max(0, defense - classDefense))
}

/** Poziom katalogowy przeciwników (1-5) dla poziomu wyprawy: świeża
 * drużyna (poziom 12) walczy z poziomem 1, co 10 poziomów wyprawy wyżej. */
export function enemyTier(expeditionLevel: number): number {
  return Math.max(1, Math.min(5, 1 + Math.floor((expeditionLevel - 12) / 10)))
}

// --- przeciwnicy w pokoju -----------------------------------------------------------

/** Liczba przeciwników zwykłych według trudności węzła (pola: najwyżej 4). */
const COUNTS: Record<string, [number, number]> = {
  easy: [1, 2],
  medium: [2, 3],
  hard: [3, 4],
}

/**
 * Przeciwnicy pokoju: zwykli z poziomu wyprawy (liczba według trudności),
 * w ostatnim pokoju boss (2 pola) i jeden zwykły. Ta sama walka dla ziarna.
 */
export function spawnEnemies(
  catalog: EnemyDef[],
  difficulty: string,
  last: boolean,
  expeditionLevel: number,
  seed: number,
): EnemyUnit[] {
  const rnd = random(seed)
  const tier = enemyTier(expeditionLevel)
  const pool = catalog.filter((e) => !e.is_boss && e.level === tier)
  const regular = pool.length ? pool : catalog.filter((e) => !e.is_boss)
  const picked: EnemyDef[] = []
  if (last) {
    const boss =
      catalog.find((e) => e.is_boss && e.level === tier) ??
      catalog.find((e) => e.is_boss)
    if (boss) picked.push(boss)
    picked.push(regular[Math.floor(rnd() * regular.length)])
  } else {
    const [lo, hi] = COUNTS[difficulty] ?? COUNTS.easy
    const count = lo + Math.floor(rnd() * (hi - lo + 1))
    for (let i = 0; i < count; i++)
      picked.push(regular[Math.floor(rnd() * regular.length)])
  }
  return picked.map((e, i) => ({
    uid: `e${i}`,
    defId: e.id,
    name: e.name,
    enemyClass: e.enemy_class,
    isBoss: e.is_boss,
    slots: e.slots,
    maxHealth: e.health,
    health: e.health,
    attack: e.attack,
    accuracy: e.accuracy,
    // przeciwnicy bez pancerza: pełne obrażenia od bohaterów (pancerz
    // dają tylko ich umiejętności na chwilę, np. Pancerna Pozycja)
    defense: 0,
    speed: e.speed,
    status: newStatus(),
  }))
}

export function newFight(
  node: string,
  enemies: EnemyUnit[],
  heroes: number[],
  seed: number,
): FightState {
  return {
    node,
    seed,
    round: 1,
    enemies,
    heroes: Object.fromEntries(heroes.map((id) => [id, newStatus()])),
    log: [],
    result: enemies.length === 0 ? "won" : null,
    rewarded: false,
    phase: "heroes",
    acted: [],
    queue: [],
  }
}

/** Nagrody za wygraną: złoto (losowo z przedziałów) i doświadczenie. */
export function fightRewards(
  fight: FightState,
  catalog: EnemyDef[],
): { gold: number; xp: number } {
  const rnd = random(fight.seed ^ 0x2f6b)
  let gold = 0
  let xp = 0
  for (const e of fight.enemies) {
    const def = catalog.find((d) => d.id === e.defId)
    if (!def) continue
    gold += def.gold_min + Math.floor(rnd() * (def.gold_max - def.gold_min + 1))
    xp += def.base_xp
  }
  return { gold, xp }
}

// --- sztuczna inteligencja przeciwników ---------------------------------------------

/** Akcja przeciwnika wybrana przez enemyAction. */
export interface EnemyAction {
  skill: SkillDef // BASIC_ATTACK albo umiejętność z katalogu
  target: number | null // bohater (pojedynczy cel) albo null (grupa, siebie)
}

/**
 * Prosta sztuczna inteligencja przeciwnika:
 * 1. ogłuszony: nic,
 * 2. umiejętność gotowa (bez odnowienia), w kolejności:
 *    - na siebie (wzmocnienie), gdy jeszcze nie działa, a on stracił
 *      zdrowie (Pancerny: zawsze),
 *    - na swoich (rozkaz, wskrzeszenie), gdy ma kogo wzmocnić / wskrzesić,
 *    - na całą drużynę, gdy żyje co najmniej dwóch bohaterów,
 *    - na jednego bohatera,
 * 3. inaczej atak podstawowy.
 * Cel pojedynczy: prowokujący bohater (chyba że atak ignoruje prowokację),
 * inaczej według rodzaju: łucznik najsłabsze zdrowie, czarownik i ataki na
 * psychikę najsłabsza psychika, rozcinanie pancerza najwyższa obrona, boss
 * najniższa obrona, wojownik i pancerny pierwszy z drużyny (czasem losowy).
 */
export function enemyAction(
  enemy: EnemyUnit,
  skills: SkillDef[],
  allies: EnemyUnit[],
  heroes: HeroUnit[],
  heroStatus: Record<number, Status>,
  rnd: () => number,
): EnemyAction | null {
  if (enemy.status.stunned > 0 || heroes.length === 0) return null
  const ready = skills.filter((s) => (enemy.status.cooldowns[s.id] ?? 0) <= 0)
  const hurt = enemy.health < enemy.maxHealth * 0.6
  const others = allies.filter((a) => a.uid !== enemy.uid && a.health > 0)
  const fallen = allies.filter((a) => a.health <= 0 && !a.isBoss)

  const pick = (s: SkillDef): EnemyAction | null => {
    const fx = parseEffects(s.effects)
    switch (s.target) {
      case "self": {
        const active =
          (fx.defense_bonus &&
            enemy.status.defenseBonus.some((t) => t.value > 0)) ||
          (fx.damage_dealt_mult && enemy.status.damageMult.length > 0) ||
          (fx.lifesteal && enemy.status.lifesteal.length > 0)
        if (active) return null
        return hurt || enemy.enemyClass === "Pancerny"
          ? { skill: s, target: null }
          : null
      }
      case "enemies_allies":
        if (fx.revive_ally_health)
          return fallen.length ? { skill: s, target: null } : null
        return others.length ? { skill: s, target: null } : null
      case "enemies":
        return heroes.length >= 2 ? { skill: s, target: null } : null
      case "enemy":
        return {
          skill: s,
          target: chooseTarget(enemy, s, heroes, heroStatus, rnd),
        }
      default:
        return null
    }
  }
  for (const kind of ["self", "enemies_allies", "enemies", "enemy"]) {
    for (const s of ready.filter((r) => r.target === kind)) {
      const action = pick(s)
      if (action) return action
    }
  }
  return {
    skill: BASIC_ATTACK,
    target: chooseTarget(enemy, BASIC_ATTACK, heroes, heroStatus, rnd),
  }
}

/** Wybór bohatera, w którego uderza przeciwnik (opis w enemyAction). */
export function chooseTarget(
  enemy: EnemyUnit,
  skill: SkillDef,
  heroes: HeroUnit[],
  heroStatus: Record<number, Status>,
  rnd: () => number,
): number {
  const fx = parseEffects(skill.effects)
  if (!fx.ignore_taunt) {
    const taunting = heroes.find((h) => (heroStatus[h.id]?.taunt ?? 0) > 0)
    if (taunting) return taunting.id
  }
  const by = (score: (h: HeroUnit) => number) =>
    heroes.reduce((best, h) => (score(h) < score(best) ? h : best)).id
  const defense = (h: HeroUnit) =>
    h.defense + sum(heroStatus[h.id]?.defenseBonus ?? [])
  if (fx.prefers_highest_defense) return by((h) => -defense(h))
  if (fx.psyche_damage || enemy.enemyClass === "Czarownik")
    return by((h) => h.psyche)
  if (enemy.enemyClass === "Łucznik") return by((h) => h.health)
  if (enemy.isBoss) return by(defense)
  // wojownik, pancerny: pierwszy z drużyny, co trzeci raz losowy
  if (rnd() < 1 / 3) return heroes[Math.floor(rnd() * heroes.length)].id
  return heroes[0].id
}

// --- tura ---------------------------------------------------------------------------

/** Zmiany statystyk bohaterów do wysłania na serwer po turze. */
export type HeroDeltas = Record<
  number,
  { health: number; psyche: number; mana: number }
>

/** Dźwięk akcji: łuk, broń biała (miecz) albo magia i wiara. */
export type ActionSound = "bow" | "sword" | "magic"

/** Dźwięk akcji w turze (po kolei, jak akcje). */
export interface SoundEvent {
  sound: ActionSound
  actor: string
}

export interface RoundResult {
  fight: FightState
  deltas: HeroDeltas
  log: string[]
  sounds: SoundEvent[]
}

// --- dźwięki akcji (pliki sounds/effects: luk, miecz, magia) ----------------------

/** Dźwięki bohaterów według klasy: atak podstawowy (id 0) i umiejętności;
 * umiejętności bez wpisu (okrzyki, postawy, uniki) są ciche. */
const HERO_SOUNDS: Record<number, Record<number, ActionSound>> = {
  // Tank: broń i tarcza
  1: { 0: "sword", 3: "sword", 4: "sword" },
  // Uzdrowiciel: cios bronią, leczenie to magia
  2: {
    0: "sword",
    7: "magic",
    8: "magic",
    9: "magic",
    10: "magic",
    11: "magic",
    12: "magic",
  },
  // Łowca: łuk (znak, sidła i odskok bez dźwięku)
  3: { 0: "bow", 14: "bow", 15: "bow", 18: "bow" },
  // Mag: wszystko magią, także atak podstawowy
  4: {
    0: "magic",
    19: "magic",
    20: "magic",
    21: "magic",
    22: "magic",
    23: "magic",
    24: "magic",
  },
  // Berserk: broń biała (szał i gniew bez dźwięku)
  5: { 0: "sword", 26: "sword", 27: "sword", 28: "sword", 30: "sword" },
  // Kleryk: cios bronią, modlitwy i błogosławieństwa to wiara
  6: {
    0: "sword",
    31: "magic",
    32: "magic",
    33: "magic",
    34: "magic",
    35: "magic",
    36: "magic",
  },
}

/** Dźwięki przeciwników (id z katalogu): atak podstawowy (id 0)
 * i umiejętności. Kły, pazury, pięści i kamień: bez dźwięku. */
const ENEMY_SOUNDS: Record<number, Record<number, ActionSound>> = {
  1: { 0: "sword", 1: "sword" }, // Szkielet Wartownik: miecz
  2: { 0: "bow", 2: "bow" }, // Zgniły Łucznik: łuk
  3: { 0: "sword", 3: "sword" }, // Goblin Włócznik: włócznia
  4: { 0: "magic", 4: "magic" }, // Goblin Szaman
  5: { 0: "sword" }, // Kościany Rycerz (Pancerna Pozycja: cicho)
  6: { 0: "magic", 6: "magic" }, // Kultysta Cienia
  10: { 0: "magic", 10: "magic" }, // Demoniczny Kusiciel
  12: { 0: "sword", 15: "sword" }, // Wódz Krwawy Kieł: topór
  13: { 0: "magic", 17: "magic", 18: "magic", 19: "magic" }, // Ilvara
  15: { 0: "magic", 23: "magic", 24: "magic", 25: "magic" }, // Morvath
}

/** Dźwięk akcji bohatera (skillId 0: atak podstawowy) albo null. */
export const heroSound = (classId: number | undefined, skillId: number) =>
  (classId !== undefined ? HERO_SOUNDS[classId]?.[skillId] : undefined) ?? null

/** Dźwięk akcji przeciwnika (skillId 0: atak podstawowy) albo null. */
export const enemySound = (defId: number, skillId: number) =>
  ENEMY_SOUNDS[defId]?.[skillId] ?? null

/**
 * Jedna tura walki: akcje bohaterów (plany) i przeciwników (enemyAction)
 * w kolejności szybkości, potem obrażenia rozłożone w czasie i upływ tur
 * efektów. Wynik: nowy stan walki i zmiany zdrowia / psychiki / many
 * bohaterów (do wysłania na serwer).
 */
function roundSession(
  fight: FightState,
  heroesIn: HeroUnit[],
  catalog: EnemyDef[],
  salt: number,
) {
  const rnd = random(fight.seed + fight.round * 7919 + salt)
  const f: FightState = structuredClone(fight)
  const heroes = heroesIn.map((h) => ({ ...h, ...(f.vitals?.[h.id] ?? {}) }))
  const deltas: HeroDeltas = Object.fromEntries(
    heroes.map((h) => [h.id, { health: 0, psyche: 0, mana: 0 }]),
  )
  const log: string[] = []
  const sounds: SoundEvent[] = []
  for (const h of heroes) f.heroes[h.id] ??= newStatus()
  const alive = () => heroes.filter((h) => h.health > 0)
  const living = () => f.enemies.filter((e) => e.health > 0)
  const skillsOf = (e: EnemyUnit) =>
    catalog.find((d) => d.id === e.defId)?.skills ?? []

  /** Obrażenia bohatera; utrata zdrowia odbiera też psychikę
   * (PSYCHE_PER_HEALTH: 50 zdrowia = −10 psychiki). Zwraca utratę psychiki. */
  const hurtHero = (h: HeroUnit, health: number, psyche: number) => {
    const dh = Math.min(health, h.health)
    h.health -= dh
    deltas[h.id].health -= dh
    const dp = Math.min(psyche + psycheFromHealth(dh), h.psyche)
    h.psyche -= dp
    deltas[h.id].psyche -= dp
    if (h.health <= 0) log.push(`${h.name} pada!`)
    return dp
  }
  const healHero = (h: HeroUnit, amount: number) => {
    const healed = Math.max(0, Math.min(100 - h.health, amount))
    h.health += healed
    deltas[h.id].health += healed
  }
  const hurtEnemy = (e: EnemyUnit, amount: number) => {
    e.health = Math.max(0, e.health - amount)
    if (e.health <= 0) log.push(`${e.name} ginie.`)
  }
  const mitigate = (
    raw: number,
    defense: number,
    ignore = 0,
    cap = MAX_DEFENSE,
  ) => raw * (1 - Math.max(0, Math.min(cap, defense * (1 - ignore))) / 100)

  // --- akcja bohatera
  // zwraca cele akcji (uid wrogów albo id bohaterów)
  const heroAct = (
    h: HeroUnit,
    plan: HeroPlan | undefined,
  ): (string | number)[] => {
    const st = f.heroes[h.id]
    if (st.stunned > 0) {
      log.push(`${h.name} jest ogłuszony.`)
      return []
    }
    let skill = h.skills.find((s) => s.id === plan?.skillId) ?? BASIC_ATTACK
    if ((st.cooldowns[skill.id] ?? 0) > 0) skill = BASIC_ATTACK
    const fx = parseEffects(skill.effects)
    if (fx.mana_cost) {
      if (h.mana === null || h.mana < fx.mana_cost) skill = BASIC_ATTACK
      else {
        h.mana -= fx.mana_cost
        deltas[h.id].mana -= fx.mana_cost
      }
    }
    const sfx = parseEffects(skill.effects)
    if (skill.cooldown > 0) st.cooldowns[skill.id] = skill.cooldown + 1
    const heroSfx = heroSound(h.classId, skill.id)
    if (heroSfx) sounds.push({ sound: heroSfx, actor: h.name })
    const dmgMult = h.damageDealt * product(st.damageMult)

    if (skill.target === "enemy" || skill.target === "enemies") {
      const targets =
        skill.target === "enemies"
          ? living()
          : [
              living().find((e) => e.uid === plan?.target) ?? living()[0],
            ].filter(Boolean)
      for (const e of targets) {
        if (rnd() * 100 >= h.accuracy) {
          log.push(`${h.name}: ${skill.name} chybia (${e.name}).`)
          continue
        }
        if (skill.power > 0) {
          const dmg = Math.max(
            1,
            Math.round(
              mitigate(
                h.attack * skill.power * dmgMult * HERO_DAMAGE_MULT,
                e.defense + sum(e.status.defenseBonus),
              ),
            ),
          )
          hurtEnemy(e, dmg)
          log.push(`${h.name}: ${skill.name} → ${e.name}, ${dmg} obrażeń.`)
          if (sfx.lifesteal) healHero(h, Math.round(dmg * sfx.lifesteal))
        } else {
          log.push(`${h.name}: ${skill.name} → ${e.name}.`)
        }
        const stun = sfx.stun ?? sfx.freeze
        if (stun) e.status.stunned = Math.max(e.status.stunned, stun)
        if (sfx.dot && skill.duration > 0)
          e.status.dots.push({
            value: Math.round(h.attack * sfx.dot * HERO_DAMAGE_MULT),
            turns: skill.duration,
          })
        if (sfx.defense_reduction && skill.duration > 0)
          e.status.defenseBonus.push({
            value: -sfx.defense_reduction,
            turns: skill.duration,
          })
      }
      if (sfx.taunt) st.taunt = Math.max(st.taunt, skill.duration || 1)
      return targets.map((e) => e.uid)
    }
    // na siebie / sojuszników
    const targets =
      skill.target === "allies"
        ? alive()
        : skill.target === "self"
          ? [h]
          : [alive().find((a) => a.id === plan?.target) ?? h]
    for (const t of targets) {
      const ts = f.heroes[t.id]
      if (sfx.heal) healHero(t, Math.round(100 * sfx.heal))
      if (sfx.hot && skill.duration > 0)
        ts.hots.push({
          value: Math.round(100 * sfx.hot),
          turns: skill.duration,
        })
      if (sfx.damage_dealt_mult && skill.duration > 0)
        ts.damageMult.push({
          value: sfx.damage_dealt_mult,
          turns: skill.duration,
        })
      if (sfx.damage_taken_mult && skill.duration > 0)
        ts.takenMult.push({
          value: sfx.damage_taken_mult,
          turns: skill.duration,
        })
      if (sfx.defense_bonus && skill.duration > 0)
        ts.defenseBonus.push({
          value: sfx.defense_bonus,
          turns: skill.duration,
        })
    }
    if (sfx.taunt) st.taunt = Math.max(st.taunt, skill.duration || 1)
    log.push(
      `${h.name}: ${skill.name}${targets.length === 1 && targets[0] !== h ? ` → ${targets[0].name}` : ""}.`,
    )
    return targets.map((t) => t.id)
  }

  // --- akcja przeciwnika (sztuczna inteligencja)
  // zwraca bohaterów, w których celował
  const enemyAct = (e: EnemyUnit): number[] => {
    const action = enemyAction(
      e,
      skillsOf(e),
      f.enemies,
      alive(),
      f.heroes,
      rnd,
    )
    if (!action) {
      if (e.status.stunned > 0) log.push(`${e.name} jest ogłuszony.`)
      return []
    }
    const { skill } = action
    const fx = parseEffects(skill.effects)
    if (skill.cooldown > 0) e.status.cooldowns[skill.id] = skill.cooldown + 1
    const enemySfx = enemySound(e.defId, skill.id)
    if (enemySfx) sounds.push({ sound: enemySfx, actor: e.name })
    const mult = product(e.status.damageMult)

    if (skill.target === "self") {
      if (fx.defense_bonus)
        e.status.defenseBonus.push({
          value: fx.defense_bonus,
          turns: skill.duration,
        })
      if (fx.damage_dealt_mult)
        e.status.damageMult.push({
          value: fx.damage_dealt_mult,
          turns: skill.duration,
        })
      if (fx.lifesteal)
        e.status.lifesteal.push({
          value: fx.lifesteal,
          turns: skill.duration || 1,
        })
      log.push(`${e.name}: ${skill.name}.`)
      return []
    }
    if (skill.target === "enemies_allies") {
      if (fx.revive_ally_health) {
        const dead = f.enemies.find((a) => a.health <= 0 && !a.isBoss)
        if (dead) {
          dead.health = Math.round(dead.maxHealth * fx.revive_ally_health)
          dead.status = newStatus()
          log.push(`${e.name}: ${skill.name}, ${dead.name} wstaje!`)
        }
      } else if (fx.ally_damage_dealt_mult) {
        for (const a of living())
          if (a.uid !== e.uid)
            a.status.damageMult.push({
              value: fx.ally_damage_dealt_mult,
              turns: skill.duration,
            })
        log.push(`${e.name}: ${skill.name}.`)
      }
      return []
    }
    const targets =
      skill.target === "enemies"
        ? alive()
        : alive().filter((h) => h.id === action.target)
    for (const h of targets) {
      const hs = f.heroes[h.id]
      if (rnd() * 100 >= e.accuracy) {
        log.push(`${e.name}: ${skill.name} chybia (${h.name}).`)
        continue
      }
      let dmg = 0
      if (skill.power > 0) {
        // pancerz bohatera: redukcja obrażeń w procentach (heroArmor)
        const armor = h.defense + sum(hs.defenseBonus)
        dmg = Math.max(
          1,
          Math.round(
            mitigate(
              e.attack * skill.power * mult,
              armor,
              fx.ignore_defense ?? 0,
              MAX_HERO_ARMOR,
            ) *
              h.damageTaken *
              product(hs.takenMult),
          ),
        )
      }
      const psyche = hurtHero(h, dmg, Math.round(fx.psyche_damage ?? 0))
      log.push(
        `${e.name}: ${skill.name} → ${h.name}${dmg ? `, ${dmg} obrażeń` : ""}${psyche ? `, −${psyche} psychiki` : ""}.`,
      )
      if (fx.stun) hs.stunned = Math.max(hs.stunned, fx.stun)
      if (fx.dot && skill.duration > 0)
        hs.dots.push({
          value: Math.round(e.attack * fx.dot),
          turns: skill.duration,
        })
      if (fx.defense_reduction && skill.duration > 0)
        hs.defenseBonus.push({
          value: -fx.defense_reduction,
          turns: skill.duration,
        })
      const steal = (fx.lifesteal ?? 0) + sum(e.status.lifesteal)
      if (steal && dmg)
        e.health = Math.min(e.maxHealth, e.health + Math.round(dmg * steal))
    }
    return targets.map((h) => h.id)
  }

  // --- koniec tury: obrażenia rozłożone w czasie, upływ efektów
  // (heroStun: false, gdy ogłuszenie bohaterów mija już po ich ruchu)
  const endOfRound = (heroStun = true) => {
    for (const h of alive()) {
      const dot = sum(f.heroes[h.id].dots)
      if (dot > 0) {
        const psyche = hurtHero(h, dot, 0)
        log.push(
          `${h.name}: ${dot} obrażeń (trucizna, ogień)${psyche ? `, −${psyche} psychiki` : ""}.`,
        )
      }
    }
    for (const h of alive()) {
      const hot = sum(f.heroes[h.id].hots)
      if (hot > 0) healHero(h, hot)
    }
    for (const e of living()) {
      const dot = sum(e.status.dots)
      if (dot > 0) {
        hurtEnemy(e, dot)
        log.push(`${e.name}: ${dot} obrażeń (trucizna, ogień).`)
      }
    }
    const tick = (s: Status, stun = true) => {
      for (const id of Object.keys(s.cooldowns))
        s.cooldowns[Number(id)] = Math.max(0, s.cooldowns[Number(id)] - 1)
      if (stun) s.stunned = Math.max(0, s.stunned - 1)
      s.taunt = Math.max(0, s.taunt - 1)
      for (const key of [
        "dots",
        "hots",
        "defenseBonus",
        "damageMult",
        "takenMult",
        "lifesteal",
      ] as const)
        s[key] = s[key]
          .map((t) => ({ ...t, turns: t.turns - 1 }))
          .filter((t) => t.turns > 0)
    }
    for (const s of Object.values(f.heroes)) tick(s, heroStun)
    for (const e of f.enemies) tick(e.status)
    f.round += 1
  }

  /** Wynik walki: nikt z wrogów nie żyje albo cała drużyna poległa. */
  const checkResult = () => {
    if (f.result) return
    if (living().length === 0) {
      f.result = "won"
      log.push("Zwycięstwo! W pokoju nie ma już wrogów.")
    } else if (alive().length === 0) {
      f.result = "lost"
      log.push("Drużyna poległa.")
    }
  }

  const finish = (): RoundResult => {
    f.log = [...f.log, ...log].slice(-40)
    f.vitals = {
      ...f.vitals,
      ...Object.fromEntries(
        heroes.map((h) => [
          h.id,
          { health: h.health, psyche: h.psyche, mana: h.mana },
        ]),
      ),
    }
    return { fight: f, deltas, log, sounds }
  }

  return {
    f,
    log,
    heroes,
    alive,
    living,
    heroAct,
    enemyAct,
    endOfRound,
    checkResult,
    finish,
  }
}

type Session = ReturnType<typeof roundSession>

/**
 * Cała tura naraz (bez gracza w pętli, np. symulacja i testy): akcje
 * bohaterów (plany; bez planu atak podstawowy) i przeciwników w kolejności
 * szybkości, potem obrażenia rozłożone w czasie i upływ tur efektów.
 */
export function resolveRound(
  fight: FightState,
  heroesIn: HeroUnit[],
  plans: Record<number, HeroPlan>,
  catalog: EnemyDef[],
): RoundResult {
  const session = roundSession(fight, heroesIn, catalog, 0)
  const { f, heroes, alive, living, heroAct, enemyAct } = session
  // --- kolejność: szybkość, bohaterowie przy remisie pierwsi
  const order = [
    ...alive().map((h) => ({
      kind: "hero" as const,
      id: h.id,
      speed: h.speed,
      tie: 0,
    })),
    ...living().map((e) => ({
      kind: "enemy" as const,
      id: e.uid,
      speed: e.speed,
      tie: 1,
    })),
  ].sort((a, b) => b.speed - a.speed || a.tie - b.tie)
  for (const turn of order) {
    if (living().length === 0 || alive().length === 0) break
    if (turn.kind === "hero") {
      const h = heroes.find((x) => x.id === turn.id)
      if (h && h.health > 0) heroAct(h, plans[h.id])
    } else {
      const e = f.enemies.find((x) => x.uid === turn.id)
      if (e && e.health > 0) enemyAct(e)
    }
  }

  session.endOfRound()
  session.checkResult()
  return session.finish()
}

/** Wynik jednego ruchu: kto działał i w kogo (podświetlenie). */
export interface StepResult extends RoundResult {
  actor: string | number // uid wroga albo id bohatera
  targets: (string | number)[]
}

const actedOf = (f: FightState) => f.acted ?? []

/** Czy bohater może teraz wykonać ruch (tura gracza, żyje, nie działał,
 * nie jest ogłuszony). */
export function canHeroAct(fight: FightState, heroId: number): boolean {
  return (
    !fight.result &&
    (fight.phase ?? "heroes") === "heroes" &&
    !actedOf(fight).includes(heroId) &&
    (fight.heroes[heroId]?.stunned ?? 0) <= 0
  )
}

/** Gdy żaden żywy bohater nie może już działać: ruch wrogów (kolejka
 * według szybkości); ogłuszenie bohaterów mija razem z ich ruchem. */
function maybeEnemyPhase(session: Session) {
  const { f, alive, living } = session
  if (f.result || (f.phase ?? "heroes") !== "heroes") return
  if (alive().some((h) => canHeroAct(f, h.id))) return
  for (const h of alive()) {
    const st = f.heroes[h.id]
    if (st && st.stunned > 0 && !actedOf(f).includes(h.id)) {
      session.log.push(`${h.name} jest ogłuszony i traci ruch.`)
    }
    if (st) st.stunned = Math.max(0, st.stunned - 1)
  }
  f.phase = "enemies"
  f.queue = [...living()].sort((a, b) => b.speed - a.speed).map((e) => e.uid)
}

/**
 * Ruch jednego bohatera (od razu po wybraniu celu): akcja, bohater nie
 * działa już w tej turze. Po ruchu ostatniego bohatera zaczyna się ruch
 * wrogów (enemyStep).
 */
export function heroStep(
  fight: FightState,
  heroesIn: HeroUnit[],
  heroId: number,
  plan: HeroPlan,
  catalog: EnemyDef[],
): StepResult | null {
  if (!canHeroAct(fight, heroId)) return null
  const session = roundSession(
    fight,
    heroesIn,
    catalog,
    101 + heroId * 13 + actedOf(fight).length,
  )
  const h = session.heroes.find((x) => x.id === heroId)
  if (!h || h.health <= 0) return null
  const targets = session.heroAct(h, plan)
  session.f.acted = [...actedOf(session.f), heroId]
  session.f.phase = "heroes"
  session.checkResult()
  maybeEnemyPhase(session)
  return { ...session.finish(), actor: heroId, targets }
}

/** Gdy nikt z drużyny nie może działać (np. wszyscy ogłuszeni): od razu
 * ruch wrogów. Zwraca null, gdy nic się nie zmienia. */
export function skipStunnedHeroes(
  fight: FightState,
  heroesIn: HeroUnit[],
  catalog: EnemyDef[],
): FightState | null {
  if (fight.result || (fight.phase ?? "heroes") !== "heroes") return null
  const session = roundSession(fight, heroesIn, catalog, 7)
  if (session.alive().length === 0) return null
  maybeEnemyPhase(session)
  return session.f.phase === "enemies" ? session.f : null
}

/**
 * Ruch następnego wroga z kolejki (sztuczna inteligencja). Po ostatnim:
 * koniec tury (trucizny, upływ efektów) i znowu ruch gracza.
 */
export function enemyStep(
  fight: FightState,
  heroesIn: HeroUnit[],
  catalog: EnemyDef[],
): StepResult | null {
  if (fight.result || fight.phase !== "enemies") return null
  const queue = [...(fight.queue ?? [])]
  const uid = queue.shift()
  const session = roundSession(
    fight,
    heroesIn,
    catalog,
    503 + 17 * queue.length,
  )
  const { f } = session
  f.queue = queue
  let targets: number[] = []
  const e = f.enemies.find((x) => x.uid === uid)
  if (e && e.health > 0 && session.alive().length > 0)
    targets = session.enemyAct(e)
  session.checkResult()
  if (!f.result && queue.length === 0) {
    session.endOfRound(false)
    session.checkResult()
    if (!f.result) {
      f.phase = "heroes"
      f.acted = []
      maybeEnemyPhase(session)
    }
  }
  return { ...session.finish(), actor: uid ?? "", targets }
}

/** Tury do końca odnowienia umiejętności bohatera (0: gotowa). */
export const cooldownLeft = (
  fight: FightState | null | undefined,
  heroId: number,
  skillId: number,
) => fight?.heroes[heroId]?.cooldowns[skillId] ?? 0
