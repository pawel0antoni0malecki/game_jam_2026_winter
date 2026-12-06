import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { CSSProperties } from "react"
import { createPortal } from "react-dom"

import {
  type ArtifactInfoPublic,
  type CharacterPublic,
  GameService,
} from "@/client"
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import useCustomToast from "@/hooks/useCustomToast"
import { elementAt, useDragGesture } from "@/hooks/useDragGesture"
import { useImageAvailable } from "@/hooks/useImageAvailable"
import { usePlayer } from "@/hooks/usePlayer"
import { type ArtRect, artifactImage, INVENTORY_SHELF_COLUMNS } from "@/lib/art"
import { describeEffects } from "@/lib/effects"
import { extractErrorMessage } from "@/utils"

/** Właściwości przegródki przekazywane przez warstwę ArtHotspots. */
export interface HotspotCellProps {
  index: number
  // położenie miejsca na grafice w procentach: [lewo, góra, prawo, dół]
  rect: ArtRect
  className: string
  style: CSSProperties
}

/**
 * Artefakty gracza z API.
 */
export function useInventoryArtifacts() {
  // najpierw profil gry (zakładany automatycznie), potem jego artefakty
  const player = usePlayer()
  return useQuery({
    queryKey: ["game", "artifacts", player.data?.id],
    queryFn: async () => (await GameService.readArtifacts()).data,
    enabled: player.isSuccess,
    retry: false,
  })
}

/** Artefakt leżący na polu (x, y) ekwipunku. */
function artifactAt(
  artifacts: ArtifactInfoPublic[] | undefined,
  x: number,
  y: number,
) {
  return artifacts?.find((a) => a.artifact.x === x && a.artifact.y === y)
}

// ruchy artefaktów idą do serwera po kolei, w kolejności przeciągnięć
const ARTIFACT_MOVES = ["game", "artifact-move"]

/** Czy punkt ekranu leży na grafice półki (razem z belkami i ramą). */
function onShelf(clientX: number, clientY: number): boolean {
  const shelf = document.querySelector("[data-shelf]")?.getBoundingClientRect()
  return (
    !!shelf &&
    clientX >= shelf.left &&
    clientX <= shelf.right &&
    clientY >= shelf.top &&
    clientY <= shelf.bottom
  )
}

/** Przegródka pod punktem ekranu albo null (poza szufladami). */
const cellAt = (x: number, y: number) => elementAt(x, y, "[data-cell]")
/** Bohater (kwadrat na pasku albo na polu) pod punktem ekranu albo null. */
const heroAt = (x: number, y: number) =>
  elementAt(x, y, "[data-artifact-target]")
/** Miejsce upuszczenia artefaktu: bohater albo szuflada. */
const targetAt = (x: number, y: number) => heroAt(x, y) ?? cellAt(x, y)

/** Zmienia artifact_id bohatera w pamięci podręcznej wszystkich list
 * (pasek, arena, budynki), żeby dymek od razu pokazał nowy artefakt. */
function setHeroArtifact(
  queryClient: ReturnType<typeof useQueryClient>,
  heroId: number,
  artifactId: number,
) {
  queryClient.setQueriesData<(CharacterPublic | null)[]>(
    { queryKey: ["game", "lists"] },
    (list) =>
      Array.isArray(list)
        ? list.map((h) =>
            h?.id === heroId ? { ...h, artifact_id: artifactId } : h,
          )
        : list,
  )
}

/**
 * Przeciąganie artefaktu:
 * - na wolną szufladę: przeskakuje do niej,
 * - na szufladę z innym artefaktem: zamieniają się miejscami,
 * - na półkę, ale nie na szufladę (belka, rama): wraca na swoje miejsce,
 * - poza grafiką półki (np. lewy pasek): zostaje usunięty z ekwipunku.
 */
function useArtifactDrag(info: ArtifactInfoPublic) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const id = info.artifact.id

  // od razu w pamięci podręcznej (synchronicznie), żeby artefakt nie mrugał
  // w starym miejscu; wczytywanie w toku przerwane bez cofania danych, bo
  // nadpisałoby zmianę starymi danymi
  const update = (fn: (list: ArtifactInfoPublic[]) => ArtifactInfoPublic[]) => {
    void queryClient.cancelQueries(
      { queryKey: ["game", "artifacts"] },
      { revert: false },
    )
    queryClient.setQueriesData<ArtifactInfoPublic[]>(
      { queryKey: ["game", "artifacts"] },
      (list) => (list ? fn(list) : list),
    )
  }
  // wczytanie od nowa dopiero po ostatnim ruchu z kolejki
  const refresh = () => {
    if (queryClient.isMutating({ mutationKey: ARTIFACT_MOVES }) <= 1)
      queryClient.invalidateQueries({ queryKey: ["game", "artifacts"] })
  }
  const queued = { mutationKey: ARTIFACT_MOVES, scope: { id: "artifact-move" } }

  const move = useMutation({
    ...queued,
    // id w danych ruchu, nie z komponentu: ruch może czekać w kolejce
    mutationFn: ({ id, x, y }: { id: number; x: number; y: number }) =>
      GameService.placeArtifact({ path: { artifact_id: id }, body: { x, y } }),
    // artefakt, który leżał na polu docelowym, dostaje stare pole przenoszonego
    onMutate: ({ id, ...to }) =>
      update((list) => {
        const self = list.find((a) => a.artifact.id === id)
        if (!self) return list
        const from = { x: self.artifact.x, y: self.artifact.y }
        return list.map((a) => {
          if (a.artifact.id === id) {
            return { ...a, artifact: { ...a.artifact, ...to } }
          }
          if (a.artifact.x === to.x && a.artifact.y === to.y) {
            return { ...a, artifact: { ...a.artifact, ...from } }
          }
          return a
        })
      }),
    onError: () => showErrorToast("Nie udało się przenieść artefaktu"),
    onSettled: refresh,
  })
  // na bohatera: zakłada; artefakt, który bohater nosił, trafia do szuflady
  // przenoszonego (zamiana)
  const equip = useMutation({
    ...queued,
    mutationFn: ({ id, heroId }: { id: number; heroId: number }) =>
      GameService.equip({
        path: { character_id: heroId },
        body: { artifact_id: id },
      }),
    onMutate: ({ id, heroId }) => {
      update((list) => {
        const self = list.find((a) => a.artifact.id === id)
        if (!self) return list
        const from = { x: self.artifact.x, y: self.artifact.y }
        return list.map((a) => {
          if (a.artifact.id === id) {
            return {
              ...a,
              artifact: { ...a.artifact, x: null, y: null },
              character_id: heroId,
            }
          }
          if (a.character_id === heroId) {
            return {
              ...a,
              artifact: { ...a.artifact, ...from },
              character_id: null,
            }
          }
          return a
        })
      })
      setHeroArtifact(queryClient, heroId, id)
    },
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: () => {
      refresh()
      // bohater i jego statystyki (obrona itd.) z nowym artefaktem; mogły się
      // wczytać przed odpowiedzią serwera
      for (const key of ["lists", "character", "combat-stats"])
        queryClient.invalidateQueries({ queryKey: ["game", key] })
    },
  })
  const remove = useMutation({
    ...queued,
    mutationFn: (id: number) =>
      GameService.deleteArtifact({ path: { artifact_id: id } }),
    onMutate: (id) =>
      update((list) => list.filter((a) => a.artifact.id !== id)),
    onError: () => showErrorToast("Nie udało się usunąć artefaktu"),
    onSettled: refresh,
  })

  const drop = (x: number, y: number) => {
    const hero = heroAt(x, y)
    if (hero) {
      equip.mutate({ id, heroId: Number(hero.dataset.artifactTarget) })
      return
    }
    const cell = cellAt(x, y)
    if (!cell) {
      // na półce, ale nie na szufladzie: nie wiadomo gdzie, więc zostaje
      if (!onShelf(x, y)) remove.mutate(id)
      return
    }
    const index = Number(cell.dataset.cell)
    const to = {
      x: index % INVENTORY_SHELF_COLUMNS,
      y: Math.floor(index / INVENTORY_SHELF_COLUMNS),
    }
    if (to.x === info.artifact.x && to.y === info.artifact.y) return
    move.mutate({ id, ...to }) // wolna szuflada albo zamiana z leżącym tam artefaktem
  }

  return useDragGesture({ findTarget: targetAt, onDrop: drop })
}

/**
 * Przegródka półki: pole (x, y) ekwipunku, gdzie x to kolumna, a y rząd
 * przegródki. Gdy leży tam artefakt, pokazuje jego grafikę, po najechaniu
 * nazwę i opis, a artefakt można przeciągnąć.
 */
export function InventoryCell({ index, className, style }: HotspotCellProps) {
  const { data: artifacts } = useInventoryArtifacts()
  const x = index % INVENTORY_SHELF_COLUMNS
  const y = Math.floor(index / INVENTORY_SHELF_COLUMNS)
  const info = artifactAt(artifacts, x, y)

  if (!info) {
    return (
      <div
        data-testid={`hotspot-${index}`}
        data-cell={index}
        className={className}
        style={style}
      />
    )
  }
  return (
    <ArtifactCell
      key={info.artifact.id}
      info={info}
      index={index}
      className={className}
      style={style}
    />
  )
}

function ArtifactCell({
  info,
  index,
  className,
  style,
}: Omit<HotspotCellProps, "rect"> & { info: ArtifactInfoPublic }) {
  const { ghost, handlers } = useArtifactDrag(info)

  return (
    <>
      {/* podczas przeciągania bez dymka */}
      <Tooltip open={ghost ? false : undefined}>
        <TooltipTrigger asChild>
          <div
            data-testid={`hotspot-${index}`}
            data-cell={index}
            data-artifact={info.definition.id}
            className={`${className} cursor-grab touch-none select-none active:cursor-grabbing`}
            style={style}
            {...handlers}
          >
            <ArtifactPicture info={info} faded={ghost !== null} />
          </div>
        </TooltipTrigger>
        <TooltipContent
          side="right"
          // [&_svg]: strzałka dymka w kolorze tła dymka
          className="pointer-events-none max-w-xs rounded-lg border border-popiol bg-sadza/95 px-4 py-3 font-gothic text-posciel [&_svg]:!bg-sadza [&_svg]:!fill-sadza"
        >
          <p className="text-lg tracking-wide text-swieca">
            {info.definition.name}
          </p>
          <p className="text-sm text-posciel/85">
            {info.definition.description}
          </p>
          <ArtifactEffects effects={info.definition.effects} />
        </TooltipContent>
      </Tooltip>
      {/* artefakt pod kursorem podczas przeciągania */}
      {ghost &&
        createPortal(
          <div
            data-testid="artifact-ghost"
            // mix-blend-screen na całości: czarne tło grafiki znika też tu
            className="pointer-events-none fixed z-50 size-24 -translate-x-1/2 -translate-y-1/2 mix-blend-screen"
            style={{ left: ghost.x, top: ghost.y }}
          >
            <ArtifactPicture info={info} />
          </div>,
          document.body,
        )}
    </>
  )
}

/** Grafika artefaktu, a dopóki pliku nie ma: jego nazwa. */
export function ArtifactPicture({
  info,
  faded = false,
}: {
  info: ArtifactInfoPublic
  // przygaszona w szufladzie, gdy jest przeciągana
  faded?: boolean
}) {
  const src = artifactImage(info.definition.id)
  const available = useImageAvailable(src)

  if (!available) {
    return (
      <span className="absolute inset-[8%] flex items-center justify-center text-center font-gothic text-sm leading-tight text-swieca">
        {info.definition.name}
      </span>
    )
  }
  return (
    <img
      src={src}
      alt={info.definition.name}
      // mix-blend-screen: czarne tło grafiki znika na ciemnej przegródce
      className={`pointer-events-none absolute inset-[8%] h-[84%] w-[84%] object-contain mix-blend-screen ${faded ? "opacity-30" : ""}`}
    />
  )
}

/** Co artefakt robi: lista efektów pod opisem w dymku. */
function ArtifactEffects({ effects }: { effects: string }) {
  const lines = describeEffects(effects)
  if (lines.length === 0) return null
  return (
    <div
      data-testid="artifact-effects"
      className="mt-2 border-t border-popiol/60 pt-2"
    >
      <p className="text-sm text-swieca">Działanie:</p>
      <ul className="text-sm">
        {lines.map((line) => (
          <li
            key={line.text}
            data-harmful={line.harmful || undefined}
            // jaśniejsza czerwień niż rana, żeby była czytelna na ciemnym dymku
            className={line.harmful ? "text-[#e2675c]" : "text-szept"}
          >
            {line.harmful ? "▼" : "▲"} {line.text}
          </li>
        ))}
      </ul>
      <p className="mt-1 text-xs text-posciel/60">
        Działa, gdy postać ma artefakt założony.
      </p>
    </div>
  )
}
