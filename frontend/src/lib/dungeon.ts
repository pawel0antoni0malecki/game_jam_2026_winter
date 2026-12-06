// Mapa lochu na wyprawie: graf warstwowy. Warstwa 0 to wejście (start),
// ostatnia to jeden węzeł końcowy (trudny). Krawędzie łączą tylko sąsiednie
// warstwy i się nie krzyżują. Gracz idzie wyłącznie do przodu: z bieżącego
// węzła na połączony węzeł z następnej warstwy.

import type { FightState } from "./combat"

export type Difficulty = "start" | "easy" | "medium" | "hard"

export interface DungeonNode {
  id: string
  layer: number
  // miejsce w warstwie, od góry
  index: number
  difficulty: Difficulty
  // pokój walki (grafika public/assets/rooms/<room>.png, 1..ROOM_COUNT);
  // wejście nie ma pokoju
  room?: number
}

export interface DungeonMap {
  layers: DungeonNode[][]
  // [z, do]: z warstwy n do warstwy n + 1
  edges: [string, string][]
}

/** Stan wyprawy zapisywany na serwerze (ExpeditionState.state). */
export interface DungeonState {
  version: 1
  map: DungeonMap
  current: string
  // odwiedzone węzły po kolei, od wejścia do bieżącego
  path: string[]
  // drużyna jest w pokoju bieżącego węzła (po wejściu na węzeł); dalej po
  // mapie dopiero po powrocie z pokoju (leaveRoom)
  inRoom?: boolean
  // walka w pokoju bieżącego węzła (lib/combat); null: pokój bez walki
  fight?: FightState | null
}

/** Liczba grafik pokoi (public/assets/rooms/1.png ... 8.png). */
export const ROOM_COUNT = 8
export const ROOMS_DIR = "/assets/rooms"
export const roomImage = (room: number) => `${ROOMS_DIR}/${room}.png`

export const DUNGEON_LAYERS = 8
const MIN_NODES = 2
const MAX_NODES = 4

/** Prosty generator liczb losowych z ziarnem (ta sama mapa dla ziarna). */
export function random(seed: number) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Trudność węzła: im głębiej, tym częściej średni i trudny. */
function pickDifficulty(layer: number, rnd: () => number): Difficulty {
  const depth = layer / (DUNGEON_LAYERS - 1) // 0..1
  const hard = 0.05 + 0.45 * depth
  const medium = 0.3
  const r = rnd()
  if (r < hard) return "hard"
  if (r < hard + medium) return "medium"
  return "easy"
}

/** Losowa mapa lochu (deterministyczna dla ziarna). */
export function generateDungeon(seed: number): DungeonMap {
  const rnd = random(seed)
  const layers: DungeonNode[][] = []
  for (let layer = 0; layer < DUNGEON_LAYERS; layer++) {
    const last = layer === DUNGEON_LAYERS - 1
    const count =
      layer === 0 || last
        ? 1
        : MIN_NODES + Math.floor(rnd() * (MAX_NODES - MIN_NODES + 1))
    layers.push(
      Array.from({ length: count }, (_, index) => ({
        id: `${layer}-${index}`,
        layer,
        index,
        difficulty:
          layer === 0 ? "start" : last ? "hard" : pickDifficulty(layer, rnd),
      })),
    )
  }
  // pokoje z osobnego strumienia losowania: układ mapy dla ziarna bez zmian
  const rooms = random(seed ^ 0x5bd1e995)
  for (const node of layers.flat()) {
    if (node.difficulty !== "start")
      node.room = 1 + Math.floor(rooms() * ROOM_COUNT)
  }
  const edges: [string, string][] = []
  for (let layer = 0; layer < DUNGEON_LAYERS - 1; layer++) {
    const from = layers[layer]
    const to = layers[layer + 1]
    const n = from.length
    const m = to.length
    for (let i = 0; i < n; i++) {
      // przedziały kolejnych węzłów rosną razem z i: krawędzie się nie
      // krzyżują, a każdy węzeł następnej warstwy ma wejście
      const lo = Math.floor((i * m) / n)
      let hi = Math.max(lo, Math.ceil(((i + 1) * m) / n) - 1)
      // czasem dodatkowe rozwidlenie na węzeł dzielony z sąsiadem poniżej
      const nextLo = i + 1 < n ? Math.floor(((i + 1) * m) / n) : m
      if (hi + 1 < m && hi + 1 <= nextLo && rnd() < 0.35) hi += 1
      for (let j = lo; j <= hi; j++) edges.push([from[i].id, to[j].id])
    }
  }
  return { layers, edges }
}

/** Nowy stan wyprawy: losowa mapa, gracz na wejściu. */
export function newDungeonState(
  seed = Math.floor(Math.random() * 2 ** 31),
): DungeonState {
  const map = generateDungeon(seed)
  const start = map.layers[0][0].id
  return { version: 1, map, current: start, path: [start] }
}

/** Czy obiekt ze stanu wyprawy to poprawny stan mapy lochu. */
export function isDungeonState(value: unknown): value is DungeonState {
  const s = value as DungeonState | null
  return (
    !!s &&
    s.version === 1 &&
    Array.isArray(s.map?.layers) &&
    Array.isArray(s.map?.edges) &&
    typeof s.current === "string" &&
    Array.isArray(s.path)
  )
}

export function findNode(map: DungeonMap, id: string) {
  return map.layers.flat().find((n) => n.id === id)
}

/** Węzły, na które można przejść z bieżącego (połączone, następna warstwa),
 * od góry. */
export function reachable(state: DungeonState): DungeonNode[] {
  const ids = new Set(
    state.map.edges.filter(([a]) => a === state.current).map(([, b]) => b),
  )
  return state.map.layers
    .flat()
    .filter((n) => ids.has(n.id))
    .sort((a, b) => a.index - b.index)
}

/** Pokój węzła; mapy zapisane przed pokojami: stały pokój z id węzła. */
export function roomOf(node: DungeonNode): number | null {
  if (node.difficulty === "start") return null
  if (node.room) return node.room
  let h = 0
  for (const c of node.id) h = (h * 31 + c.charCodeAt(0)) >>> 0
  return 1 + (h % ROOM_COUNT)
}

/** Przejście na węzeł (tylko osiągalny, nie z pokoju): drużyna wchodzi do
 * jego pokoju. Inaczej stan bez zmian. */
export function moveTo(state: DungeonState, id: string): DungeonState {
  if (state.inRoom) return state
  if (!reachable(state).some((n) => n.id === id)) return state
  return { ...state, current: id, path: [...state.path, id], inRoom: true }
}

/** Powrót z pokoju na mapę (po walce, gdy nie ma już wrogów). */
export function leaveRoom(state: DungeonState): DungeonState {
  return state.inRoom ? { ...state, inRoom: false, fight: null } : state
}

/** Czy gracz doszedł do końca lochu (ostatnia warstwa; po wyjściu z pokoju
 * końcowego widać okno powrotu do miasta). */
export function atEnd(state: DungeonState): boolean {
  return findNode(state.map, state.current)?.layer === DUNGEON_LAYERS - 1
}
