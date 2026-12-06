import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import {
  type CharacterDetailsPublic,
  type CharacterPublic,
  type CombatStatsPublic,
  ExpeditionService,
  GameService,
} from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import {
  canHeroAct,
  type EnemyDef,
  type EnemyUnit,
  enemyStep,
  type FightState,
  fightRewards,
  type HeroPlan,
  type HeroUnit,
  heroArmor,
  heroStep,
  newFight,
  type StepResult,
  skipStunnedHeroes,
  spawnEnemies,
} from "@/lib/combat"
import type { DungeonNode, DungeonState } from "@/lib/dungeon"
import { playEffect } from "@/lib/sound"
import { extractErrorMessage } from "@/utils"

/** Katalog przeciwników (dane stałe, raz na grę). */
export function useEnemyCatalog() {
  return useQuery({
    queryKey: ["game", "catalog", "enemies"],
    staleTime: Number.POSITIVE_INFINITY,
    queryFn: async () =>
      (await GameService.readEnemyCatalog()).data as EnemyDef[],
  })
}

/** Ziarno walki: to samo dla tej samej mapy i węzła (odświeżenie strony). */
function fightSeed(state: DungeonState, node: DungeonNode): number {
  const text = `${state.map.edges.length}|${state.map.layers
    .flat()
    .map((n) => n.room ?? 0)
    .join("")}|${node.id}`
  let h = 2166136261
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

/** Testy: pokoje bez wrogów (window.__peacefulRooms ustawiane przez test). */
const peaceful = () =>
  navigator.webdriver &&
  !!(window as unknown as { __peacefulRooms?: boolean }).__peacefulRooms

/** Testy: wrogowie z 10 razy większym zdrowiem (window.__toughEnemies),
 * żeby zdążyli zaatakować, zanim drużyna ich pokona. */
const tough = (enemies: EnemyUnit[]) =>
  navigator.webdriver &&
  (window as unknown as { __toughEnemies?: boolean }).__toughEnemies
    ? enemies.map((e) => ({
        ...e,
        health: e.health * 10,
        maxHealth: e.maxHealth * 10,
      }))
    : enemies

/** Bazowa obrona klas (do redukcji obrażeń pancerzem, heroArmor). */
export function useClassDefense() {
  return useQuery({
    queryKey: ["game", "catalog", "classes"],
    queryFn: async () => (await GameService.readClasses()).data,
    staleTime: Number.POSITIVE_INFINITY,
    select: (classes) => new Map(classes.map((c) => [c.id, c.defense])),
  }).data
}

/** Bohaterowie drużyny ze statystykami bojowymi i umiejętnościami. */
function useHeroUnits(party: CharacterPublic[]): HeroUnit[] | null {
  const classDefense = useClassDefense()
  const results = useQueries({
    queries: party.flatMap((hero) => {
      const key = [
        hero.id,
        hero.level,
        hero.psyche,
        hero.weapon_level,
        hero.armor_level,
        hero.artifact_id,
      ]
      return [
        {
          queryKey: ["game", "character", ...key],
          queryFn: async () =>
            (
              await GameService.readCharacter({
                path: { character_id: hero.id },
              })
            ).data as unknown,
          // po zmianie psychiki / poziomu: stare dane do czasu nowych (walka
          // nie zatrzymuje się na wczytywanie)
          placeholderData: (previous: unknown) => previous,
        },
        {
          queryKey: ["game", "combat-stats", ...key],
          queryFn: async () =>
            (
              await GameService.readCombatStats({
                path: { character_id: hero.id },
              })
            ).data as unknown,
          // po zmianie psychiki / poziomu: stare dane do czasu nowych (walka
          // nie zatrzymuje się na wczytywanie)
          placeholderData: (previous: unknown) => previous,
        },
      ]
    }),
  })
  // drużyna jeszcze się wczytuje: bez bohaterów nie ma tury (inaczej walka
  // byłaby od razu przegrana)
  if (party.length === 0 || !classDefense || results.some((r) => !r.data))
    return null
  return party.map((hero, i) => {
    const details = results[2 * i].data as CharacterDetailsPublic
    const stats = results[2 * i + 1].data as CombatStatsPublic
    return {
      id: hero.id,
      name: hero.name,
      classId: hero.class_id,
      health: hero.health,
      psyche: hero.psyche,
      mana: hero.mana,
      attack: stats.attack,
      accuracy: stats.accuracy,
      // pancerz bohatera: redukcja obrażeń w procentach
      defense: heroArmor(
        hero.class_id,
        stats.defense,
        classDefense.get(hero.class_id) ?? stats.defense,
      ),
      speed: stats.speed,
      damageDealt: stats.damage_dealt_mult,
      damageTaken: stats.damage_taken_mult,
      skills: details.skills,
    }
  })
}

/**
 * Walka w pokoju bieżącego węzła: przy wejściu losuje przeciwników (zapis
 * w stanie wyprawy), „Koniec tury” rozgrywa turę (lib/combat: akcje
 * bohaterów i sztuczna inteligencja wrogów), wysyła zmiany zdrowia /
 * psychiki / many bohaterów, a po zwycięstwie nagrody.
 */
export function useRoomFight({
  state,
  node,
  level,
  party,
  update,
}: {
  state: DungeonState
  node: DungeonNode | undefined
  level: number
  party: CharacterPublic[]
  update: (fn: (now: DungeonState) => DungeonState) => void
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const { data: catalog } = useEnemyCatalog()
  const heroes = useHeroUnits(party)
  const fight =
    state.inRoom && node && state.fight?.node === node.id ? state.fight : null

  // wejście do pokoju: nowa walka (raz na węzeł)
  const needsFight =
    !!state.inRoom && !!node && state.fight?.node !== node.id && !!catalog
  useEffect(() => {
    if (!needsFight || !node || !catalog) return
    const seed = fightSeed(state, node)
    const last = node.difficulty === "hard" && !state.map.layers[node.layer + 1]
    const enemies = peaceful()
      ? []
      : tough(spawnEnemies(catalog, node.difficulty, last, level, seed))
    const next = newFight(
      node.id,
      enemies,
      party.map((h) => h.id),
      seed,
    )
    if (enemies.length === 0) next.rewarded = true
    update((now) =>
      now.fight?.node === node.id ? now : { ...now, fight: next },
    )
  }, [needsFight, node, catalog, level, party, state, update])

  const refreshParty = () =>
    queryClient.invalidateQueries({
      predicate: (q) =>
        q.queryKey[0] === "game" && q.queryKey[1] !== "expedition",
    })

  // kto teraz działa (złoto) i w kogo (czerwień); w trakcie ruchu
  // (dźwięk) gracz nie może wykonać kolejnego
  const [highlight, setHighlight] = useState<Highlight | null>(null)
  const busy = useRef(false)
  const [, setTick] = useState(0)

  /** Zmiany zdrowia / psychiki / many na serwer (śmierć liczy serwer). */
  const sendDeltas = async (step: StepResult) => {
    for (const [id, d] of Object.entries(step.deltas)) {
      if (!d.health && !d.psyche && !d.mana) continue
      const result = (
        await GameService.changeStats({
          path: { character_id: Number(id) },
          body: {
            health_delta: d.health,
            psyche_delta: d.psyche,
            mana_delta: d.mana,
          },
        })
      ).data
      if (result.died) toast.error(`${result.name ?? "Bohater"} ginie w lochu`)
    }
  }

  /** Nagrody po wygranej i odnowienie many (raz na walkę). */
  const reward = async (next: FightState) => {
    if (next.result !== "won" || next.rewarded || !catalog) return
    const { gold, xp } = fightRewards(next, catalog)
    const granted = (
      await ExpeditionService.fightRewards({
        body: { fight_id: `${next.node}-${next.seed}`, gold, xp },
      })
    ).data
    next.rewarded = true
    toast(`Zwycięstwo: +${granted.gold} złota, +${granted.xp} doświadczenia`)
    // po każdej walce w pokoju: mana magów się odnawia (serwer, raz na walkę,
    // bo nagroda za tę samą walkę drugi raz kończy się błędem)
    const mana = (await ExpeditionService.manaRegen()).data
    if (mana.length > 0) toast("Mana magów odnawia się po walce")
  }

  /** Jeden ruch: stan walki od razu, podświetlenie i dźwięk do końca
   * ścieżki dźwiękowej (co najmniej chwilę), zapis na serwerze. */
  const runStep = async (step: StepResult) => {
    const next = step.fight
    setHighlight({ actor: step.actor, targets: step.targets })
    update((now) => ({ ...now, fight: next }))
    const sounds = step.sounds.map((s, i) => playEffect(s.sound, i * 0.2))
    // ruch trwa do końca dźwięku (i co najmniej chwilę), nawet gdy zapis
    // na serwerze się nie uda
    const [saved] = await Promise.allSettled([
      sendDeltas(step).then(() => reward(next)),
      ...sounds,
      wait(stepPause()),
    ])
    if (saved.status === "rejected") {
      console.error("Zapis ruchu walki:", saved.reason)
      showErrorToast(extractErrorMessage(saved.reason as Error))
    } else if (next.rewarded) {
      update((now) => ({ ...now, fight: { ...next } }))
    }
    setHighlight(null)
    void refreshParty()
  }

  const ready = !!fight && !!heroes?.length && !!catalog

  /** Ruch bohatera (od razu po wybraniu celu). */
  const act = (heroId: number, plan: HeroPlan) => {
    if (!fight || !heroes || !catalog || busy.current) return false
    const step = heroStep(fight, heroes, heroId, plan, catalog)
    if (!step) return false
    busy.current = true
    void runStep(step).finally(() => {
      busy.current = false
      setTick((t) => t + 1)
    })
    return true
  }

  // ruch wrogów: jeden po drugim, każdy do końca swojego dźwięku
  useEffect(() => {
    if (!ready || !fight || !heroes || !catalog || busy.current) return
    if (fight.result) return
    if ((fight.phase ?? "heroes") === "heroes") {
      // wszyscy bohaterowie ogłuszeni: od razu wrogowie
      const skipped = skipStunnedHeroes(fight, heroes, catalog)
      if (skipped) update((now) => ({ ...now, fight: skipped }))
      return
    }
    const step = enemyStep(fight, heroes, catalog)
    if (!step) return
    busy.current = true
    void runStep(step).finally(() => {
      busy.current = false
      setTick((t) => t + 1)
    })
  })

  const canAct = (heroId: number) =>
    ready && !!fight && !highlight && !busy.current && canHeroAct(fight, heroId)

  return { fight, heroes, catalog, act, canAct, highlight, ready }
}

/** Podświetlenie ruchu: kto działa (uid wroga albo id bohatera) i cele. */
export interface Highlight {
  actor: string | number
  targets: (string | number)[]
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** Najkrótszy czas ruchu (ms), gdy dźwięk jest krótszy albo go nie ma;
 * testy mogą go skrócić (window.__stepMs). */
const stepPause = () =>
  (window as unknown as { __stepMs?: number }).__stepMs ?? 700

export type RoomFight = ReturnType<typeof useRoomFight>
