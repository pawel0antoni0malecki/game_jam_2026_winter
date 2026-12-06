import { expect, test } from "@playwright/test"

import {
  BASIC_ATTACK,
  canHeroAct,
  chooseTarget,
  type EnemyDef,
  type EnemyUnit,
  enemyAction,
  enemySound,
  enemyStep,
  enemyTier,
  type FightState,
  fightRewards,
  HERO_DAMAGE_MULT,
  type HeroUnit,
  heroArmor,
  heroSound,
  heroStep,
  newFight,
  psycheFromHealth,
  resolveRound,
  type SkillDef,
  spawnEnemies,
} from "../src/lib/combat"
import { random } from "../src/lib/dungeon"

// Walka liczona w przeglądarce (bez przeglądarki w testach): sztuczna
// inteligencja przeciwników, rodzaje ataków i przebieg tury.

const skill = (
  id: number,
  target: string,
  power: number,
  duration: number,
  cooldown: number,
  effects = "",
): SkillDef => ({
  id,
  name: `U${id}`,
  target,
  power,
  duration,
  cooldown,
  effects,
})

const enemyDef = (
  id: number,
  level: number,
  enemy_class: string,
  skills: SkillDef[],
  stats: Partial<EnemyDef> = {},
): EnemyDef => ({
  id,
  name: `Wróg ${id}`,
  level,
  enemy_class,
  is_boss: enemy_class === "Boss",
  slots: enemy_class === "Boss" ? 2 : 1,
  health: 80,
  attack: 15,
  accuracy: 100,
  defense: 0,
  speed: 5,
  base_xp: enemy_class === "Boss" ? 300 : 100,
  gold_min: 100,
  gold_max: 200,
  skills,
  ...stats,
})

// jak w danych gry: po 2 zwykłych i boss na poziom (tu poziomy 1-2)
const CATALOG: EnemyDef[] = [
  enemyDef(1, 1, "Wojownik", [skill(1, "enemy", 1.2, 0, 2)]),
  enemyDef(2, 1, "Łucznik", [skill(2, "enemy", 0.8, 3, 3, "dot=0.30")]),
  enemyDef(
    11,
    1,
    "Boss",
    [
      skill(11, "enemy", 1.2, 3, 3, "dot=0.30"),
      skill(12, "enemies", 0.5, 0, 4, "psyche_damage=8"),
      skill(13, "self", 0, 2, 5, "damage_dealt_mult=1.30"),
    ],
    { health: 300 },
  ),
  enemyDef(3, 2, "Wojownik", [
    skill(3, "enemy", 1.3, 0, 2, "ignore_defense=0.30"),
  ]),
  enemyDef(4, 2, "Czarownik", [skill(4, "enemy", 0, 0, 3, "psyche_damage=12")]),
  enemyDef(
    12,
    2,
    "Boss",
    [
      skill(14, "enemies_allies", 0, 2, 5, "ally_damage_dealt_mult=1.25"),
      skill(
        15,
        "enemy",
        1.8,
        2,
        3,
        "defense_reduction=20; prefers_highest_defense=1",
      ),
      skill(16, "enemies", 0, 0, 4, "psyche_damage=10"),
    ],
    { health: 375 },
  ),
]

const hero = (id: number, stats: Partial<HeroUnit> = {}): HeroUnit => ({
  id,
  name: `Bohater ${id}`,
  health: 100,
  psyche: 100,
  mana: null,
  attack: 20,
  accuracy: 100,
  defense: 10,
  speed: 4,
  damageDealt: 1,
  damageTaken: 1,
  skills: [],
  ...stats,
})

/** Wrogowie z zapasem zdrowia: bohaterowie zadają podwójne obrażenia, a te
 * testy sprawdzają kolejność ruchów, nie to, kto pierwszy padnie. */
const tough = (enemies: EnemyUnit[]) =>
  enemies.map((e) => ({
    ...e,
    health: e.health * 4,
    maxHealth: e.maxHealth * 4,
  }))

const unit = (def: EnemyDef, uid = "e0", stats: Partial<EnemyUnit> = {}) =>
  ({
    uid,
    defId: def.id,
    name: def.name,
    enemyClass: def.enemy_class,
    isBoss: def.is_boss,
    slots: def.slots,
    maxHealth: def.health,
    health: def.health,
    attack: def.attack,
    accuracy: def.accuracy,
    defense: def.defense,
    speed: def.speed,
    status: {
      cooldowns: {},
      stunned: 0,
      taunt: 0,
      dots: [],
      hots: [],
      defenseBonus: [],
      damageMult: [],
      takenMult: [],
      lifesteal: [],
    },
    ...stats,
  }) as EnemyUnit

const [warrior, archer, ratKing, spearman, shaman, chief] = CATALOG
const noStatus = () => ({}) as Record<number, never>
const rnd = () => random(7)

test.describe("Przeciwnicy w pokoju", () => {
  test("Poziom przeciwników rośnie z poziomem wyprawy (1-5)", () => {
    expect(enemyTier(1)).toBe(1)
    expect(enemyTier(12)).toBe(1)
    expect(enemyTier(22)).toBe(2)
    expect(enemyTier(40)).toBe(3)
    expect(enemyTier(500)).toBe(5)
  })

  test("Liczba wrogów według trudności; tylko zwykli z poziomu wyprawy", () => {
    const ranges = { easy: [1, 2], medium: [2, 3], hard: [3, 4] } as const
    for (const [difficulty, [lo, hi]] of Object.entries(ranges)) {
      const counts = new Set<number>()
      for (let seed = 1; seed < 60; seed++) {
        const enemies = spawnEnemies(CATALOG, difficulty, false, 22, seed)
        counts.add(enemies.length)
        for (const e of enemies) {
          expect(e.isBoss).toBe(false)
          expect([3, 4]).toContain(e.defId)
          expect(e.health).toBe(e.maxHealth)
        }
      }
      expect([...counts].sort()).toEqual(
        Array.from({ length: hi - lo + 1 }, (_, i) => lo + i),
      )
    }
  })

  test("Ostatni pokój: boss poziomu i jeden zwykły", () => {
    const enemies = spawnEnemies(CATALOG, "hard", true, 12, 5)
    expect(enemies).toHaveLength(2)
    expect(enemies[0]).toMatchObject({ defId: 11, isBoss: true, slots: 2 })
    expect(enemies[1].isBoss).toBe(false)
  })

  test("Ta sama walka dla tego samego ziarna", () => {
    expect(spawnEnemies(CATALOG, "hard", false, 12, 42)).toEqual(
      spawnEnemies(CATALOG, "hard", false, 12, 42),
    )
  })

  test("Nagrody: złoto z przedziałów, doświadczenie z wrogów", () => {
    const fight = newFight(
      "1-0",
      spawnEnemies(CATALOG, "hard", false, 12, 3),
      [1],
      3,
    )
    const { gold, xp } = fightRewards(fight, CATALOG)
    expect(xp).toBe(fight.enemies.length * 100)
    expect(gold).toBeGreaterThanOrEqual(fight.enemies.length * 100)
    expect(gold).toBeLessThanOrEqual(fight.enemies.length * 200)
  })

  test("Pokój bez wrogów jest od razu wygrany", () => {
    expect(newFight("1-0", [], [1], 1).result).toBe("won")
  })
})

test.describe("Sztuczna inteligencja przeciwników", () => {
  const party = [
    hero(1, { health: 90, psyche: 70, defense: 30 }),
    hero(2, { health: 40, psyche: 90, defense: 5 }),
    hero(3, { health: 70, psyche: 20, defense: 15 }),
  ]

  test("Ogłuszony nic nie robi", () => {
    const e = unit(warrior)
    e.status.stunned = 1
    expect(
      enemyAction(e, warrior.skills, [e], party, noStatus(), rnd()),
    ).toBeNull()
  })

  test("Gotowa umiejętność przed atakiem podstawowym; w odnowieniu: atak", () => {
    const e = unit(warrior)
    expect(
      enemyAction(e, warrior.skills, [e], party, noStatus(), rnd())?.skill.id,
    ).toBe(1)
    e.status.cooldowns[1] = 2
    expect(
      enemyAction(e, warrior.skills, [e], party, noStatus(), rnd())?.skill,
    ).toBe(BASIC_ATTACK)
  })

  test("Łucznik celuje w bohatera z najmniejszym zdrowiem", () => {
    const e = unit(archer)
    expect(
      enemyAction(e, archer.skills, [e], party, noStatus(), rnd())?.target,
    ).toBe(2)
  })

  test("Czarownik i ataki na psychikę: najsłabsza psychika", () => {
    const e = unit(shaman)
    expect(
      enemyAction(e, shaman.skills, [e], party, noStatus(), rnd())?.target,
    ).toBe(3)
  })

  test("Boss: najniższa obrona; rozcinanie pancerza: najwyższa", () => {
    const boss = unit(ratKing)
    expect(chooseTarget(boss, BASIC_ATTACK, party, noStatus(), rnd())).toBe(2)
    const c = unit(chief)
    expect(chooseTarget(c, chief.skills[1], party, noStatus(), rnd())).toBe(1)
  })

  test("Prowokacja ściąga ataki; nurkowanie ją ignoruje", () => {
    const taunt = { 3: { taunt: 2 } } as unknown as Parameters<
      typeof chooseTarget
    >[3]
    const e = unit(archer)
    expect(chooseTarget(e, BASIC_ATTACK, party, taunt, rnd())).toBe(3)
    const dive = skill(8, "enemy", 1.6, 0, 3, "ignore_taunt=1")
    expect(chooseTarget(e, dive, party, taunt, rnd())).toBe(2)
  })

  test("Wojownik bije zwykle pierwszego z drużyny", () => {
    const e = unit(spearman)
    const r = random(99)
    const hits = Array.from({ length: 60 }, () =>
      chooseTarget(e, BASIC_ATTACK, party, noStatus(), r),
    )
    const first = hits.filter((id) => id === 1).length
    expect(first).toBeGreaterThan(30)
    expect(new Set(hits).size).toBeGreaterThan(1)
  })

  test("Atak na całą drużynę, gdy żyje co najmniej dwóch bohaterów", () => {
    const e = unit(ratKing)
    e.status.cooldowns[11] = 1
    const action = enemyAction(e, ratKing.skills, [e], party, noStatus(), rnd())
    expect(action).toMatchObject({ skill: { id: 12 }, target: null })
    const alone = enemyAction(
      e,
      ratKing.skills,
      [e],
      party.slice(0, 1),
      noStatus(),
      rnd(),
    )
    expect(alone?.skill.id).not.toBe(12)
  })

  test("Wzmocnienie na siebie dopiero po utracie zdrowia i nie dwa razy", () => {
    const e = unit(ratKing)
    const first = enemyAction(e, ratKing.skills, [e], party, noStatus(), rnd())
    expect(first?.skill.id).not.toBe(13)
    e.health = 100
    expect(
      enemyAction(e, ratKing.skills, [e], party, noStatus(), rnd())?.skill.id,
    ).toBe(13)
    e.status.damageMult.push({ value: 1.3, turns: 2 })
    expect(
      enemyAction(e, ratKing.skills, [e], party, noStatus(), rnd())?.skill.id,
    ).not.toBe(13)
  })

  test("Rozkaz dla towarzyszy tylko, gdy ma kogo wzmocnić", () => {
    const c = unit(chief, "e0")
    expect(
      enemyAction(c, chief.skills, [c], party, noStatus(), rnd())?.skill.id,
    ).not.toBe(14)
    const ally = unit(spearman, "e1")
    expect(
      enemyAction(c, chief.skills, [c, ally], party, noStatus(), rnd())?.skill
        .id,
    ).toBe(14)
  })
})

test.describe("Tura walki", () => {
  const fightWith = (
    enemies: EnemyUnit[],
    heroes: HeroUnit[],
    seed = 11,
  ): FightState =>
    newFight(
      "1-0",
      enemies,
      heroes.map((h) => h.id),
      seed,
    )

  test("Przeciwnicy ranią bohaterów; zmiany do wysłania na serwer", () => {
    const heroes = [hero(1), hero(2)]
    const enemies = spawnEnemies(CATALOG, "hard", false, 12, 4)
    const { fight, deltas, log } = resolveRound(
      fightWith(enemies, heroes),
      heroes,
      {},
      CATALOG,
    )
    expect(fight.round).toBe(2)
    const lost = deltas[1].health + deltas[2].health
    expect(lost).toBeLessThan(0)
    expect(log.some((l) => l.startsWith("Wróg"))).toBe(true)
  })

  test("Ten sam wynik tury dla tego samego stanu", () => {
    const heroes = [hero(1), hero(2)]
    const f = fightWith(spawnEnemies(CATALOG, "medium", false, 12, 8), heroes)
    expect(resolveRound(f, heroes, {}, CATALOG)).toEqual(
      resolveRound(f, heroes, {}, CATALOG),
    )
  })

  test("Bez planu bohater atakuje pierwszego wroga; plan wybiera cel", () => {
    const heroes = [hero(1, { speed: 9 })]
    const enemies = [unit(warrior, "e0"), unit(warrior, "e1")]
    const auto = resolveRound(fightWith(enemies, heroes), heroes, {}, CATALOG)
    expect(auto.fight.enemies[0].health).toBeLessThan(80)
    expect(auto.fight.enemies[1].health).toBe(80)
    const aimed = resolveRound(
      fightWith(enemies, heroes),
      heroes,
      { 1: { skillId: null, target: "e1" } },
      CATALOG,
    )
    expect(aimed.fight.enemies[0].health).toBe(80)
    expect(aimed.fight.enemies[1].health).toBeLessThan(80)
  })

  test("Trucizna rani na koniec tury; odnowienie liczone w turach", () => {
    const heroes = [hero(1)]
    const e = unit(archer)
    const { fight, log } = resolveRound(
      fightWith([e], heroes),
      heroes,
      {},
      CATALOG,
    )
    expect(fight.heroes[1].dots).toHaveLength(1)
    expect(log.some((l) => l.includes("trucizna"))).toBe(true)
    expect(fight.enemies[0].status.cooldowns[2]).toBe(3)
  })

  test("Atak na psychikę odbiera psychikę, nie zdrowie", () => {
    const heroes = [hero(1)]
    const { deltas } = resolveRound(
      fightWith([unit(shaman)], heroes),
      heroes,
      {},
      CATALOG,
    )
    expect(deltas[1]).toMatchObject({ health: 0, psyche: -12 })
  })

  test("Ogłuszony bohater traci turę", () => {
    const heroes = [
      hero(1, { skills: [skill(50, "enemy", 0.5, 0, 3, "stun=1")], speed: 9 }),
    ]
    const e = unit(warrior)
    let f = fightWith([e], heroes)
    const stun = resolveRound(
      f,
      heroes,
      { 1: { skillId: 50, target: "e0" } },
      CATALOG,
    )
    expect(stun.log.some((l) => l.includes("jest ogłuszony"))).toBe(true)
    f = stun.fight
    expect(f.heroes[1].cooldowns[50]).toBe(3)
  })

  test("Wygrana, gdy nikt z wrogów nie żyje; przegrana, gdy drużyna", () => {
    const strong = [hero(1, { attack: 1000, speed: 9 })]
    const won = resolveRound(
      fightWith([unit(warrior)], strong),
      strong,
      {},
      CATALOG,
    )
    expect(won.fight.result).toBe("won")
    const weak = [hero(1, { health: 1, speed: 1, accuracy: 0 })]
    const lost = resolveRound(
      fightWith([unit(warrior)], weak),
      weak,
      {},
      CATALOG,
    )
    expect(lost.fight.result).toBe("lost")
    expect(lost.deltas[1].health).toBe(-1)
  })

  test("Leczenie sojusznika nie przekracza 100 zdrowia", () => {
    const healer = hero(1, {
      skills: [skill(7, "ally", 0, 0, 3, "heal=0.70")],
      speed: 9,
    })
    const hurt = hero(2, { health: 50 })
    const { deltas } = resolveRound(
      fightWith([unit(shaman)], [healer, hurt]),
      [healer, hurt],
      { 1: { skillId: 7, target: 2 } },
      CATALOG,
    )
    expect(deltas[2].health).toBe(50)
  })
})

test.describe("Dźwięki akcji", () => {
  const fightWith = (enemies: EnemyUnit[], heroes: HeroUnit[]): FightState =>
    newFight(
      "1-0",
      tough(enemies),
      heroes.map((h) => h.id),
      11,
    )
  const gargoyle = enemyDef(8, 4, "Łucznik", [
    skill(8, "enemy", 1.6, 0, 3, "ignore_taunt=1"),
  ])
  const enemySounds = (def: EnemyDef) => {
    const heroes = [hero(1)]
    return resolveRound(fightWith([unit(def)], heroes), heroes, {}, [
      ...CATALOG,
      def,
    ]).sounds.map((s) => s.sound)
  }

  test("Przeciwnicy: łuk, broń biała, magia; pazury bez dźwięku", () => {
    expect(enemySounds(archer)).toEqual(["bow"])
    expect(enemySounds(warrior)).toEqual(["sword"])
    expect(enemySounds(spearman)).toEqual(["sword"])
    expect(enemySounds(shaman)).toEqual(["magic"])
    expect(enemySounds(gargoyle)).toEqual([])
  })

  test("Tabela przeciwników: bossowie według umiejętności", () => {
    expect(enemySound(12, 0)).toBe("sword") // Wódz: topór
    expect(enemySound(12, 15)).toBe("sword") // Miażdżący Topór
    expect(enemySound(12, 16)).toBeNull() // Krzyk Wojny
    expect(enemySound(13, 18)).toBe("magic") // Wezwanie Zmarłych
    expect(enemySound(15, 23)).toBe("magic") // Ogień Otchłani
    expect(enemySound(11, 0)).toBeNull() // Król Szczurów: kły
    expect(enemySound(14, 22)).toBeNull() // Garrok: głaz
    expect(enemySound(9, 0)).toBeNull() // Piekielny Ogar
    expect(enemySound(5, 0)).toBe("sword") // Kościany Rycerz
    expect(enemySound(5, 5)).toBeNull() // Pancerna Pozycja
  })

  test("Tabela bohaterów: broń biała, łuk, magia i wiara", () => {
    expect(heroSound(1, 0)).toBe("sword") // Tank: atak
    expect(heroSound(1, 3)).toBe("sword") // Uderzenie Tarczą
    expect(heroSound(1, 1)).toBeNull() // Prowokacja
    expect(heroSound(2, 0)).toBe("sword") // Uzdrowiciel: atak bronią
    expect(heroSound(2, 7)).toBe("magic") // Potężne Uzdrowienie
    expect(heroSound(3, 0)).toBe("bow") // Łowca
    expect(heroSound(3, 13)).toBeNull() // Znak Łowcy
    expect(heroSound(4, 0)).toBe("magic") // Mag: atak magią
    expect(heroSound(4, 19)).toBe("magic") // Kula Ognia
    expect(heroSound(5, 27)).toBe("sword") // Krwawy Cios
    expect(heroSound(5, 25)).toBeNull() // Szał Bojowy
    expect(heroSound(6, 0)).toBe("sword") // Kleryk: atak bronią
    expect(heroSound(6, 31)).toBe("magic") // Modlitwa o Witalność
    expect(heroSound(6, 33)).toBe("magic") // Święty Płomień
    expect(heroSound(undefined, 0)).toBeNull()
  })

  test("Bohater: dźwięk także dla czarów na sojuszników; ogłuszony cicho", () => {
    const healer = hero(1, {
      classId: 2,
      speed: 9,
      skills: [skill(7, "ally", 0, 0, 3, "heal=0.70")],
    })
    const enemy = [unit(warrior, "e0", { speed: 1, accuracy: 0 })]
    const heal = resolveRound(
      fightWith(enemy, [healer]),
      [healer],
      { 1: { skillId: 7, target: 1 } },
      CATALOG,
    )
    expect(heal.sounds[0]).toEqual({ sound: "magic", actor: healer.name })
    const f = fightWith(enemy, [healer])
    f.heroes[1].stunned = 1
    const stunned = resolveRound(f, [healer], {}, CATALOG)
    expect(stunned.sounds.filter((s) => s.actor === healer.name)).toEqual([])
  })

  test("Łowca: atak i strzały z łuku; znak łowcy bez dźwięku", () => {
    const hunterSkills = [
      skill(13, "enemy", 0, 3, 3, "mark_damage_taken_mult=1.25"),
      skill(14, "enemy", 2.5, 0, 3),
      skill(15, "enemies", 0.8, 2, 4, "slow=25"),
    ]
    const hunter = hero(1, { classId: 3, skills: hunterSkills, speed: 9 })
    const enemy = () => [unit(gargoyle, "e0", { speed: 1, accuracy: 0 })]
    const sounds = (skillId: number | null) =>
      resolveRound(
        fightWith(enemy(), [hunter]),
        [hunter],
        { 1: { skillId, target: "e0" } },
        [...CATALOG, gargoyle],
      ).sounds
    const shot = [{ sound: "bow", actor: hunter.name }]
    expect(sounds(null)).toEqual(shot)
    expect(sounds(14)).toEqual(shot)
    expect(sounds(15)).toEqual(shot)
    expect(sounds(13)).toEqual([])
  })

  test("Kolejność dźwięków jak kolejność akcji (szybkość)", () => {
    const hunter = hero(1, { classId: 3, speed: 9 })
    const slowArcher = unit(archer, "e0", { speed: 1, accuracy: 0 })
    const tank = hero(2, { classId: 1, speed: 5 })
    const { sounds } = resolveRound(
      fightWith([slowArcher], [hunter, tank]),
      [hunter, tank],
      {},
      CATALOG,
    )
    expect(sounds.map((s) => `${s.actor}:${s.sound}`)).toEqual([
      `${hunter.name}:bow`,
      `${tank.name}:sword`,
      `${archer.name}:bow`,
    ])
  })
})

test.describe("Ruch po ruchu", () => {
  const fightWith = (enemies: EnemyUnit[], heroes: HeroUnit[]): FightState =>
    newFight(
      "1-0",
      tough(enemies),
      heroes.map((h) => h.id),
      21,
    )
  const party = [hero(1), hero(2)]
  const twoEnemies = () => [
    unit(warrior, "e0", { speed: 3, accuracy: 100 }),
    unit(archer, "e1", { speed: 8, accuracy: 100 }),
  ]

  test("Bohater działa od razu i tylko raz w turze", () => {
    const f = fightWith(twoEnemies(), party)
    expect(canHeroAct(f, 1)).toBe(true)
    const step = heroStep(f, party, 1, { skillId: null, target: "e1" }, CATALOG)
    if (!step) throw new Error("brak ruchu")
    expect(step.actor).toBe(1)
    expect(step.targets).toEqual(["e1"])
    expect(step.fight.enemies[1].health).toBeLessThan(f.enemies[1].health)
    expect(step.fight.acted).toEqual([1])
    expect(step.fight.phase).toBe("heroes")
    expect(canHeroAct(step.fight, 1)).toBe(false)
    expect(
      heroStep(step.fight, party, 1, { skillId: null, target: "e1" }, CATALOG),
    ).toBeNull()
    // wrogowie jeszcze nie działali
    expect(step.fight.heroes && step.deltas[2].health).toBe(0)
  })

  test("Po ostatnim bohaterze wrogowie po kolei (szybsi pierwsi), potem tura 2", () => {
    let f = fightWith(twoEnemies(), party)
    f = heroStep(f, party, 1, { skillId: null, target: "e0" }, CATALOG)
      ?.fight as FightState
    f = heroStep(f, party, 2, { skillId: null, target: "e0" }, CATALOG)
      ?.fight as FightState
    expect(f.phase).toBe("enemies")
    expect(f.queue).toEqual(["e1", "e0"])
    expect(
      heroStep(f, party, 1, { skillId: null, target: "e0" }, CATALOG),
    ).toBeNull()

    const first = enemyStep(f, party, CATALOG)
    if (!first) throw new Error("brak ruchu wroga")
    expect(first.actor).toBe("e1")
    expect(first.targets).toHaveLength(1)
    expect(first.fight.phase).toBe("enemies")
    expect(first.fight.round).toBe(1)
    const second = enemyStep(first.fight, party, CATALOG)
    if (!second) throw new Error("brak ruchu wroga")
    expect(second.actor).toBe("e0")
    expect(second.fight.round).toBe(2)
    expect(second.fight.phase).toBe("heroes")
    expect(second.fight.acted).toEqual([])
    expect(enemyStep(second.fight, party, CATALOG)).toBeNull()
  })

  test("Zdrowie bohaterów liczone dalej ze stanu walki", () => {
    let f = fightWith([unit(warrior, "e0", { accuracy: 100 })], [hero(1)])
    f = heroStep(f, [hero(1)], 1, { skillId: null, target: "e0" }, CATALOG)
      ?.fight as FightState
    const hit = enemyStep(f, [hero(1)], CATALOG)
    if (!hit) throw new Error("brak ruchu wroga")
    const health = hit.fight.vitals?.[1].health ?? 100
    expect(health).toBeLessThan(100)
    // dane z serwera jeszcze stare (100), walka liczy od stanu walki
    const next = heroStep(
      hit.fight,
      [hero(1)],
      1,
      { skillId: null, target: "e0" },
      CATALOG,
    )
    expect(next?.fight.vitals?.[1].health).toBe(health)
  })

  test("Ogłuszony przez wroga bohater traci ruch w następnej turze", () => {
    const golem = enemyDef(7, 4, "Pancerny", [
      skill(7, "enemy", 1.5, 0, 4, "stun=1"),
    ])
    const heroes = [hero(1), hero(2)]
    let f = fightWith([unit(golem, "e0", { accuracy: 100 })], heroes)
    f = heroStep(f, heroes, 1, { skillId: null, target: "e0" }, [
      ...CATALOG,
      golem,
    ])?.fight as FightState
    f = heroStep(f, heroes, 2, { skillId: null, target: "e0" }, [
      ...CATALOG,
      golem,
    ])?.fight as FightState
    const stun = enemyStep(f, heroes, [...CATALOG, golem])
    if (!stun) throw new Error("brak ruchu wroga")
    const victim = stun.targets[0] as number
    const other = victim === 1 ? 2 : 1
    expect(stun.fight.round).toBe(2)
    expect(canHeroAct(stun.fight, victim)).toBe(false)
    expect(canHeroAct(stun.fight, other)).toBe(true)
    // ruch drugiego kończy turę gracza (ogłuszony traci ruch)
    const after = heroStep(
      stun.fight,
      heroes,
      other,
      { skillId: null, target: "e0" },
      [...CATALOG, golem],
    )
    expect(after?.fight.phase).toBe("enemies")
    expect(after?.fight.heroes[victim].stunned).toBe(0)
    expect(after?.log.some((l) => l.includes("traci ruch"))).toBe(true)
  })

  test("Wygrana od razu po ruchu bohatera, który zabił ostatniego wroga", () => {
    const strong = [hero(1, { attack: 1000 }), hero(2)]
    const step = heroStep(
      fightWith([unit(warrior)], strong),
      strong,
      1,
      { skillId: null, target: "e0" },
      CATALOG,
    )
    expect(step?.fight.result).toBe("won")
  })
})

test.describe("Pancerz bohaterów", () => {
  test("Redukcja na start: Tank 85%, Berserk 20%, reszta 50%", () => {
    expect(heroArmor(1, 30, 30)).toBe(85)
    expect(heroArmor(5, 12, 12)).toBe(20)
    for (const id of [2, 3, 4, 6]) expect(heroArmor(id, 10, 10)).toBe(50)
  })

  test("Ulepszony pancerz i artefakty dodają się; najwyżej 95%", () => {
    expect(heroArmor(4, 15, 5)).toBe(60)
    expect(heroArmor(1, 60, 30)).toBe(95)
  })

  test("Obrażenia od wroga zmniejszone o pancerz", () => {
    const hitWith = (armor: number) => {
      const h = hero(1, { defense: armor })
      return -resolveRound(
        newFight(
          "1-0",
          [unit(warrior, "e0", { attack: 100, accuracy: 100 })],
          [1],
          3,
        ),
        [h],
        { 1: { skillId: null, target: "e0" } },
        [{ ...warrior, skills: [] }],
      ).deltas[1].health
    }
    expect(hitWith(85)).toBe(15)
    expect(hitWith(50)).toBe(50)
    expect(hitWith(20)).toBe(80)
  })
})

test.describe("Przeciwnicy bez pancerza", () => {
  test("Wrogowie w pokoju mają pancerz 0 (także z obroną w katalogu)", () => {
    const armored = enemyDef(5, 1, "Pancerny", [], { defense: 35 })
    for (const e of spawnEnemies([armored], "hard", false, 12, 4))
      expect(e.defense).toBe(0)
  })

  test("Bohater zadaje pełne obrażenia; pancerz tylko z umiejętności", () => {
    const armored = enemyDef(5, 1, "Pancerny", [], { defense: 35 })
    const [e] = spawnEnemies([armored], "easy", false, 12, 4)
    // atak 20 razy 2 (podwójne obrażenia bohaterów) = 40
    const h = hero(1, { attack: 20, accuracy: 100, speed: 9 })
    const plain = resolveRound(newFight("1-0", [e], [1], 3), [h], {}, [armored])
    expect(plain.fight.enemies[0].health).toBe(80 - 40)
    const guarded = structuredClone(e)
    guarded.status.defenseBonus.push({ value: 20, turns: 2 })
    const buffed = resolveRound(newFight("1-0", [guarded], [1], 3), [h], {}, [
      armored,
    ])
    expect(buffed.fight.enemies[0].health).toBe(80 - 32)
  })
})

test.describe("Opis nagród", () => {
  test("Odmiana: 1 artefakt, 3 artefakty, 5 artefaktów", async () => {
    const { artifactsLabel } = await import(
      "../src/components/Dungeon/ExpeditionRewards"
    )
    expect(artifactsLabel(1)).toBe("1 artefakt")
    expect(artifactsLabel(3)).toBe("3 artefakty")
    expect(artifactsLabel(5)).toBe("5 artefaktów")
    expect(artifactsLabel(12)).toBe("12 artefaktów")
    expect(artifactsLabel(22)).toBe("22 artefakty")
  })
})

test.describe("Utrata psychiki od obrażeń", () => {
  const fightWith = (enemies: EnemyUnit[], heroes: HeroUnit[], seed = 11) =>
    newFight(
      "1-0",
      enemies,
      heroes.map((h) => h.id),
      seed,
    )

  test("20% utraconego zdrowia: 50 zdrowia = −10 psychiki", () => {
    expect(psycheFromHealth(50)).toBe(10)
    expect(psycheFromHealth(100)).toBe(20)
    expect(psycheFromHealth(15)).toBe(3)
    expect(psycheFromHealth(2)).toBe(0)
    expect(psycheFromHealth(0)).toBe(0)
    expect(psycheFromHealth(-30)).toBe(0) // leczenie nie odbiera psychiki
  })

  test("Cios wroga: psychika spada o 20% obrażeń", () => {
    let checked = 0
    for (let seed = 1; seed < 60 && checked < 5; seed++) {
      const heroes = [hero(1)]
      const { deltas, fight } = resolveRound(
        fightWith([unit(warrior)], heroes, seed),
        heroes,
        {},
        CATALOG,
      )
      if (deltas[1].health === 0) continue // wróg chybił
      checked++
      expect(deltas[1].psyche).toBe(-psycheFromHealth(-deltas[1].health))
      // pasek psychiki w walce pokazuje to samo
      expect(fight.vitals?.[1]?.psyche).toBe(100 + deltas[1].psyche)
    }
    expect(checked).toBe(5)
  })

  test("Atak na psychikę bez obrażeń: tylko jego psychika", () => {
    const heroes = [hero(1)]
    const { deltas } = resolveRound(
      fightWith([unit(shaman)], heroes),
      heroes,
      {},
      CATALOG,
    )
    expect(deltas[1]).toMatchObject({ health: 0, psyche: -12 })
  })

  test("Psychika nie spada poniżej zera", () => {
    const heroes = [hero(1, { psyche: 1, health: 100, defense: 0 })]
    for (let seed = 1; seed < 40; seed++) {
      const { deltas } = resolveRound(
        {
          ...fightWith(
            [unit(warrior)],
            heroes.map((h) => ({ ...h })),
          ),
          seed,
        },
        heroes.map((h) => ({ ...h })),
        {},
        CATALOG,
      )
      expect(deltas[1].psyche).toBeGreaterThanOrEqual(-1)
    }
  })
})

test.describe("Obrażenia bohaterów razy 2", () => {
  test("Atak 20, siła 1, wróg bez pancerza: 40 obrażeń", () => {
    expect(HERO_DAMAGE_MULT).toBe(2)
    const heroes = [hero(1, { attack: 20, accuracy: 100 })]
    const e = unit(warrior, "e0", { health: 500, maxHealth: 500 })
    const fight = newFight("1-0", [e], [1], 3)
    const step = heroStep(
      fight,
      heroes,
      1,
      { skillId: 0, target: "e0" },
      CATALOG,
    )
    expect(step).not.toBeNull()
    expect(step?.fight.enemies[0].health).toBe(500 - 40)
    expect(step?.fight.log.some((l) => l.includes("40 obrażeń"))).toBe(true)
  })
})
