import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { toast } from "sonner"

import { ExpeditionService, type ExpeditionStatePublic } from "@/client"
import { useExpedition } from "@/components/Arena/Expedition"
import useCustomToast from "@/hooks/useCustomToast"
import { usePlayer } from "@/hooks/usePlayer"
import {
  atEnd,
  type Difficulty,
  type DungeonNode,
  type DungeonState,
  findNode,
  isDungeonState,
  leaveRoom,
  moveTo,
  newDungeonState,
  reachable,
} from "@/lib/dungeon"
import { showExpeditionRewards } from "@/lib/expeditionRewards"
import { extractErrorMessage } from "@/utils"
import { DungeonRoom } from "./DungeonRoom"

// kolory węzłów; bieżący węzeł zawsze niebieski
const CURRENT = "#3b7fd9"
const COLORS: Record<Difficulty, string> = {
  start: CURRENT,
  easy: "#3fae5a",
  medium: "#e08a2c",
  hard: "#c8231f",
}
const NAMES: Record<Difficulty, string> = {
  start: "Wejście",
  easy: "Łatwy",
  medium: "Średni",
  hard: "Trudny",
}
// złota obwódka wybranego węzła
const GOLD = "#e0b34a"

// rysunek w układzie 1000 x 560, skalowany do ekranu
const W = 1000
const H = 560
const R = 26

function position(node: DungeonNode, layers: number, count: number) {
  const x = 70 + (node.layer * (W - 140)) / (layers - 1)
  const y = ((node.index + 1) * H) / (count + 1)
  return { x, y }
}

/**
 * Mapa lochu: węzły w warstwach od lewej do prawej. Bieżący węzeł niebieski,
 * pozostałe według trudności. Strzałki ↑ ↓ wybierają jeden z węzłów, na
 * które można przejść (złota obwódka); → albo Enter przechodzi. Myszą:
 * kliknięcie osiągalnego węzła. Cofać się nie można.
 */
export function DungeonMap() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { showErrorToast } = useCustomToast()
  const player = usePlayer()
  const { data: expedition, isSuccess } = useExpedition()
  const key = ["game", "expedition", player.data?.id]

  const raw = expedition?.state
  const state = isDungeonState(raw) ? raw : null

  // zapis stanu po każdym ruchu, po kolei (kolejność ruchów)
  const save = useMutation({
    scope: { id: "dungeon-state" },
    mutationFn: (next: DungeonState) =>
      ExpeditionService.saveState({ body: { state: { ...next } } }),
    onMutate: (next) =>
      queryClient.setQueryData<ExpeditionStatePublic | null>(key, (e) =>
        e ? { ...e, state: { ...next } } : e,
      ),
    onError: (error) => {
      showErrorToast(extractErrorMessage(error))
      queryClient.invalidateQueries({ queryKey: ["game", "expedition"] })
    },
  })

  // wyprawa sprzed map (bez mapy w stanie): nowa mapa
  useEffect(() => {
    if (expedition && !isDungeonState(expedition.state) && !save.isPending)
      save.mutate(newDungeonState())
  }, [expedition, save])

  const options = useMemo(() => (state ? reachable(state) : []), [state])
  const [selected, setSelected] = useState(0)
  // po przejściu: wybór od pierwszego osiągalnego
  // biome-ignore lint/correctness/useExhaustiveDependencies: tylko po ruchu
  useEffect(() => setSelected(0), [state?.current])

  // najnowszy stan od razu po ruchu (przed przerysowaniem): szybkie
  // naciśnięcia strzałki idą krok po kroku, a nie dwa razy z tego samego węzła
  const latest = useRef<DungeonState | null>(state)
  latest.current = state
  const go = (id: string | undefined) => {
    const now = latest.current
    if (!now || !id) return
    const next = moveTo(now, id)
    if (next === now) return
    latest.current = next
    save.mutate(next)
  }
  // zmiana stanu w pokoju (walka): od najnowszego stanu, zapis po kolei
  const update = useCallback(
    (fn: (now: DungeonState) => DungeonState) => {
      const now = latest.current
      if (!now) return
      const next = fn(now)
      if (next === now) return
      latest.current = next
      save.mutate(next)
    },
    [save.mutate],
  )
  // z pokoju (bez wrogów) z powrotem na mapę
  const leave = () => {
    const now = latest.current
    if (!now?.inRoom) return
    const next = leaveRoom(now)
    latest.current = next
    save.mutate(next)
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // w pokoju strzałki nie działają: powrót tylko przyciskiem
      if (!latest.current || latest.current.inRoom) return
      if (reachable(latest.current).length === 0) return
      if (e.key === "ArrowDown") {
        setSelected((s) => (s + 1) % options.length)
      } else if (e.key === "ArrowUp") {
        setSelected((s) => (s - 1 + options.length) % options.length)
      } else if (e.key === "ArrowRight" || e.key === "Enter" || e.key === " ") {
        // wybór liczony od bieżącego węzła z najnowszego stanu
        const now = latest.current
        const choices = now ? reachable(now) : []
        go(choices[Math.min(selected, choices.length - 1)]?.id)
      } else {
        return
      }
      e.preventDefault()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  })

  const finish = useMutation({
    mutationFn: (success: boolean) =>
      ExpeditionService.finish({ body: { success } }),
    onSuccess: ({ data }, success) => {
      toast(success ? "Drużyna wróciła z lochu" : "Drużyna zawróciła z wyprawy")
      // udana wyprawa: okno z artefaktami (3 za wyprawę i za awanse)
      if (success && data) showExpeditionRewards(data)
      navigate({ to: "/expedition" })
    },
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["game"] }),
  })

  if (!isSuccess) return null
  if (!expedition) {
    return (
      <div
        data-testid="dungeon-none"
        className="mx-auto mt-24 max-w-md rounded-lg border border-popiol bg-sadza/90 p-6 text-center font-gothic text-posciel"
      >
        <p className="text-xl">Nie trwa żadna wyprawa.</p>
        <Link
          to="/expedition"
          className="mt-3 inline-block text-swieca underline"
        >
          Do ekspedycji
        </Link>
      </div>
    )
  }
  if (!state) return null

  const { layers } = state.map
  const nodes = layers.flat()
  const where = new Map(
    nodes.map((n) => [
      n.id,
      position(n, layers.length, layers[n.layer].length),
    ]),
  )
  const visited = new Set(state.path)
  const open = new Set(options.map((n) => n.id))
  const chosen = options[Math.min(selected, options.length - 1)]?.id
  const walked = new Set(
    state.path.slice(1).map((id, i) => `${state.path[i]}>${id}`),
  )
  const end = atEnd(state) && !state.inRoom
  const here = findNode(state.map, state.current)

  return (
    <div
      data-testid="dungeon"
      className="relative flex h-[calc(100svh-16rem)] min-h-96 flex-col gap-3 rounded-xl border border-popiol/70 bg-sadza/85 p-4 font-gothic text-posciel"
    >
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <h1 className="text-2xl text-swieca">
          Loch · poziom {expedition.level}
        </h1>
        <Legend />
        <p className="text-sm text-posciel/70">
          ↑ ↓ wybór drogi · → albo Enter: idź dalej
        </p>
        <button
          type="button"
          data-testid="dungeon-retreat"
          onClick={() => finish.mutate(false)}
          disabled={finish.isPending}
          className="ml-auto rounded-sm border border-popiol bg-sadza px-4 py-1 transition-colors hover:bg-popiol disabled:opacity-60"
        >
          Zawróć
        </button>
      </div>

      {/* obszar mapy: okno końca lochu na jego środku */}
      <div data-testid="dungeon-area" className="relative min-h-0 flex-1">
        {/* drużyna w pokoju węzła: pokój zasłania mapę */}
        {state.inRoom && here && (
          <DungeonRoom
            key={here.id}
            state={state}
            node={here}
            level={expedition.level}
            update={update}
            onLeave={leave}
            onDefeat={() => finish.mutate(false)}
            leaving={finish.isPending}
          />
        )}
        <svg
          role="img"
          aria-label="Mapa lochu"
          viewBox={`0 0 ${W} ${H}`}
          className={`h-full w-full ${state.inRoom ? "invisible" : ""}`}
        >
          {state.map.edges.map(([a, b]) => {
            const p = where.get(a)
            const q = where.get(b)
            if (!p || !q) return null
            const onPath = walked.has(`${a}>${b}`)
            const next = a === state.current
            return (
              <line
                key={`${a}>${b}`}
                data-testid="dungeon-edge"
                data-from={a}
                data-to={b}
                x1={p.x}
                y1={p.y}
                x2={q.x}
                y2={q.y}
                stroke={onPath ? CURRENT : next ? "#d8d2c4" : "#5a5650"}
                strokeOpacity={onPath || next ? 0.95 : 0.55}
                strokeWidth={onPath ? 5 : next ? 3.5 : 2.5}
                strokeDasharray={onPath || next ? undefined : "6 6"}
              />
            )
          })}
          {nodes.map((node) => {
            const p = where.get(node.id)
            if (!p) return null
            const current = node.id === state.current
            const reach = open.has(node.id)
            const isSelected = node.id === chosen
            const passed = visited.has(node.id) && !current
            const status = current
              ? "current"
              : reach
                ? "reachable"
                : passed
                  ? "visited"
                  : "locked"
            return (
              // biome-ignore lint/a11y/noStaticElementInteractions: mysz obok klawiatury (strzałki obsłużone globalnie)
              <g
                key={node.id}
                data-testid="dungeon-node"
                data-node={node.id}
                data-difficulty={node.difficulty}
                data-status={status}
                data-selected={isSelected || undefined}
                className={reach ? "cursor-pointer" : undefined}
                opacity={status === "locked" ? 0.55 : passed ? 0.45 : 1}
                onMouseEnter={() =>
                  reach &&
                  setSelected(options.findIndex((n) => n.id === node.id))
                }
                onClick={() => reach && go(node.id)}
              >
                <title>{current ? "Tu jesteś" : NAMES[node.difficulty]}</title>
                {isSelected && (
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={R + 9}
                    fill="none"
                    stroke={GOLD}
                    strokeWidth={6}
                  />
                )}
                <circle
                  data-role="node"
                  cx={p.x}
                  cy={p.y}
                  r={R}
                  fill={current ? CURRENT : COLORS[node.difficulty]}
                  stroke={current ? "#cfe0ff" : "#0b0b0d"}
                  strokeWidth={current ? 4 : 3}
                />
                {current && <circle cx={p.x} cy={p.y} r={8} fill="#ffffff" />}
              </g>
            )
          })}
        </svg>

        {end && (
          // na środku mapy, w poziomie i w pionie
          <div
            data-testid="dungeon-end"
            className="absolute top-1/2 left-1/2 flex w-fit -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-3 rounded-lg border border-swieca/60 bg-sadza/95 px-8 py-6 text-center shadow-2xl"
          >
            <p className="text-xl text-swieca">Dotarłeś do końca lochu</p>
            <button
              type="button"
              data-testid="dungeon-return"
              onClick={() => finish.mutate(true)}
              disabled={finish.isPending}
              className="rounded-sm border border-popiol bg-ostrzezenie px-5 py-1 text-lg transition-colors hover:bg-swieca disabled:opacity-60"
            >
              Wróć do miasta
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

function Legend() {
  const items: [string, string][] = [
    [CURRENT, "Tu jesteś"],
    [COLORS.easy, "Łatwy"],
    [COLORS.medium, "Średni"],
    [COLORS.hard, "Trudny"],
  ]
  return (
    <ul data-testid="dungeon-legend" className="flex gap-4 text-sm">
      {items.map(([color, label]) => (
        <li key={label} className="flex items-center gap-1.5">
          <span
            className="size-3.5 rounded-full"
            style={{ background: color }}
          />
          {label}
        </li>
      ))}
      <li className="flex items-center gap-1.5">
        <span
          className="size-3.5 rounded-full border-2"
          style={{ borderColor: GOLD }}
        />
        Wybrany
      </li>
    </ul>
  )
}
