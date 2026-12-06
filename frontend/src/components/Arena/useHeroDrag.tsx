import {
  type QueryClient,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import {
  type CharacterPublic,
  GameService,
  type PlayerPublic,
  type PricesPublic,
} from "@/client"
import { setForgeHero } from "@/components/Forge/forgeStore"
import useCustomToast from "@/hooks/useCustomToast"
import { elementAt, useDragGesture } from "@/hooks/useDragGesture"
import { PLAYER_QUERY_KEY } from "@/hooks/usePlayer"
import { extractErrorMessage } from "@/utils"

/** Listy z polami na bohaterów: arena i wyprawa (drużyna wyprawy), łóżka
 * lecznicy, cele psychiatryka. */
export type PlaceList = "expedition" | "infirmary" | "psychiatric"

/** Skąd jest przeciągany bohater: z paska (drużyna) albo z pola. */
export type HeroSource =
  | { list: "active" }
  | { list: PlaceList; slot: number }
  // kowadło w kuźni: bohater nie zmienia listy w grze (forgeStore)
  | { list: "forge" }

type HeroOp =
  | { kind: "move"; list: "active" | PlaceList; position?: number }
  | { kind: "swap"; other: number }

/** Ruch z kolejki: bohater i miejsce startowe zapamiętane w chwili upuszczenia
 * (komponent pola może potem pokazywać już innego bohatera). */
type HeroMove = { hero: CharacterPublic; from: HeroSource; op: HeroOp }

// ruchy bohaterów idą do serwera po kolei (jeden po drugim), w kolejności
// przeciągnięć: szybkie przeciągnięcia nie wyprzedzają się
const HERO_MOVES = ["game", "hero-move"]

/**
 * Atrybuty pola, na które można upuścić bohatera. Zablokowane miejsca ich
 * nie mają (upuszczenie tam jak poza polami).
 */
export function dropPlace(list: PlaceList, slot: number, hero?: number) {
  return {
    "data-drop-list": list,
    "data-drop-slot": slot,
    "data-hero": hero,
  }
}

const placeAt = (x: number, y: number) => elementAt(x, y, "[data-drop-list]")

// --- pamięć podręczna list (zmiana od razu, przed odpowiedzią serwera) ------------
// Kształty danych: drużyna wyprawy to 4 miejsca (bohater albo null), pozostałe
// listy to bohaterowie po kolei.

type Slots = (CharacterPublic | null)[]

function editList<T>(qc: QueryClient, list: string, fn: (data: T) => T) {
  qc.setQueriesData<T>({ queryKey: ["game", "lists", list] }, (data) =>
    data === undefined ? data : fn(data),
  )
}

/**
 * Zmiana złota przy ruchu (jak na serwerze): wejście do lecznicy /
 * psychiatryka kosztuje cenę leczenia, wyjście ją zwraca; z budynku do
 * budynku najpierw zwrot, potem nowa opłata. Bez cennika: null.
 */
function goldChange(
  prices: PricesPublic | undefined,
  from: HeroSource,
  op: HeroOp,
): number | null {
  if (op.kind === "swap" || op.list === from.list) return 0
  if (!prices) return null
  const stay = (list: string) =>
    list === "infirmary"
      ? prices.heal_health_cost
      : list === "psychiatric"
        ? prices.heal_psyche_cost
        : 0
  return stay(from.list) - stay(op.list)
}

function applyHeroOp(qc: QueryClient, { hero, from, op }: HeroMove) {
  if (op.kind === "swap") {
    if (from.list === "expedition") {
      editList<Slots>(qc, "expedition", (slots) => {
        const a = slots.findIndex((h) => h?.id === hero.id)
        const b = slots.findIndex((h) => h?.id === op.other)
        if (a < 0 || b < 0) return slots
        const next = [...slots]
        ;[next[a], next[b]] = [next[b], next[a]]
        return next
      })
    } else {
      editList<CharacterPublic[]>(qc, from.list, (heroes) => {
        const a = heroes.findIndex((h) => h.id === hero.id)
        const b = heroes.findIndex((h) => h.id === op.other)
        if (a < 0 || b < 0) return heroes
        const next = [...heroes]
        ;[next[a], next[b]] = [next[b], next[a]]
        return next
      })
    }
    return
  }
  // zdjęcie z listy źródłowej
  if (from.list === "expedition") {
    editList<Slots>(qc, "expedition", (slots) =>
      slots.map((h) => (h?.id === hero.id ? null : h)),
    )
  } else {
    editList<CharacterPublic[]>(qc, from.list, (heroes) =>
      heroes.filter((h) => h.id !== hero.id),
    )
  }
  // położenie na liście docelowej (drużyna wyprawy: na wskazanym miejscu,
  // pozostałe: na końcu, jak na serwerze)
  if (op.list === "expedition") {
    editList<Slots>(qc, "expedition", (slots) =>
      slots.map((h, i) => (i === (op.position ?? 0) - 1 ? hero : h)),
    )
  } else {
    editList<CharacterPublic[]>(qc, op.list, (heroes) => [...heroes, hero])
  }
}

/**
 * Przeciąganie bohatera:
 * - z paska na wolne pole: trafia na to pole (arena i wyprawa: lista
 *   "expedition" na tym miejscu; łóżko: "infirmary"; cela: "psychiatric"),
 * - na zajęte pole z innej listy: nic się nie dzieje,
 * - z pola na inne pole tej samej listy: przechodzi tam, a z zajętym
 *   zamienia się miejscami,
 * - z pola poza pola: wraca na pasek (lista "active").
 * Zmiana widać od razu; gdy serwer odmówi, listy wczytują się od nowa.
 */
export function useHeroDrag(hero: CharacterPublic, from: HeroSource) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const action = useMutation({
    mutationKey: HERO_MOVES,
    scope: { id: "hero-move" },
    mutationFn: async ({ hero, op }: HeroMove) => {
      if (op.kind === "swap") {
        await GameService.swap({
          body: { character_a_id: hero.id, character_b_id: op.other },
        })
      } else {
        await GameService.move({
          path: { character_id: hero.id },
          body: { target_list: op.list, position: op.position },
        })
      }
    },
    // od razu (synchronicznie, przed odpowiedzią serwera); wczytywanie
    // w toku przerwane bez cofania danych, bo nadpisałoby zmianę starymi
    onMutate: (move) => {
      void queryClient.cancelQueries(
        { queryKey: ["game", "lists"] },
        { revert: false },
      )
      applyHeroOp(queryClient, move)
      // złoto w liczniku od razu
      const change = goldChange(prices(), move.from, move.op)
      if (change) {
        queryClient.setQueryData<PlayerPublic>(PLAYER_QUERY_KEY, (p) =>
          p ? { ...p, gold: p.gold + change } : p,
        )
      }
    },
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: () => {
      // wczytanie od nowa dopiero po ostatnim ruchu z kolejki
      if (queryClient.isMutating({ mutationKey: HERO_MOVES }) <= 1) {
        queryClient.invalidateQueries({ queryKey: ["game", "lists"] })
        queryClient.invalidateQueries({ queryKey: PLAYER_QUERY_KEY })
      }
    },
  })

  const prices = () =>
    queryClient.getQueryData<PricesPublic>(["game", "prices"])

  const send = (op: HeroOp) => {
    // za mało złota na pobyt w lecznicy / psychiatryku: bohater zostaje
    const change = goldChange(prices(), from, op) ?? 0
    const gold =
      queryClient.getQueryData<PlayerPublic>(PLAYER_QUERY_KEY)?.gold ?? 0
    if (gold + change < 0) {
      showErrorToast(
        `Za mało złota na pobyt (masz ${gold.toLocaleString("pl-PL")})`,
      )
      return
    }
    action.mutate({ hero, from, op })
  }

  const drop = (x: number, y: number) => {
    const place = placeAt(x, y)
    // kowadło: tylko stan strony, bez ruchu w grze
    if (place?.dataset.dropList === "forge") {
      setForgeHero(hero.id)
      return
    }
    if (from.list === "forge") {
      // z kowadła gdziekolwiek indziej: wraca na pasek
      setForgeHero(null)
      return
    }
    if (!place) {
      if (from.list !== "active") send({ kind: "move", list: "active" })
      return
    }
    const list = place.dataset.dropList as PlaceList
    const index = Number(place.dataset.dropSlot)
    const occupant = place.dataset.hero ? Number(place.dataset.hero) : null
    const sameList = from.list === list
    if (sameList && from.slot === index) return
    if (occupant !== null) {
      // zajęte: zamiana tylko w obrębie jednej listy
      if (sameList) send({ kind: "swap", other: occupant })
      return
    }
    if (list === "expedition") {
      send({ kind: "move", list, position: index + 1 })
    } else if (!sameList) {
      // łóżka i cele zajmuje się po kolei: kolejność na liście = miejsce
      send({ kind: "move", list })
    }
  }

  return useDragGesture({ findTarget: placeAt, onDrop: drop })
}
