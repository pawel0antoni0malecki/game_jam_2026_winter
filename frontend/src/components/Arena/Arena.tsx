import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"
import { toast } from "sonner"

import { ArenaService, type CharacterPublic, GameService } from "@/client"
import { HeroSquare, useClassNames } from "@/components/Heroes/HeroBar"
import type { HotspotCellProps } from "@/components/Inventory/InventoryCell"
import useCustomToast from "@/hooks/useCustomToast"
import { usePlayer } from "@/hooks/usePlayer"
import { ARENA_SLOTS } from "@/lib/art"
import { extractErrorMessage } from "@/utils"
import { ArenaFight } from "./ArenaFight"
import { ARENA_STATUS_KEY, useArenaStatus } from "./useArenaMatch"
import { dropPlace } from "./useHeroDrag"

/**
 * Drużyna na arenie: bohaterowie z listy "expedition" z ich miejscami 1-4
 * (pole areny = miejsce - 1). Miejsce bierzemy ze szczegółów bohatera.
 */
export function useArenaParty() {
  const player = usePlayer()
  return useQuery({
    queryKey: ["game", "lists", "expedition", player.data?.id],
    enabled: player.isSuccess,
    queryFn: async () => {
      const heroes = (
        await GameService.readList({ path: { list_type: "expedition" } })
      ).data
      const details = await Promise.all(
        heroes.map(
          async (hero) =>
            (
              await GameService.readCharacter({
                path: { character_id: hero.id },
              })
            ).data,
        ),
      )
      const slots: (CharacterPublic | null)[] = ARENA_SLOTS.map(() => null)
      for (const d of details) slots[d.position - 1] = d.character
      return slots
    },
  })
}

/** Pole areny (i wyprawy: ta sama drużyna): wolne albo z bohaterem. */
export function ArenaSlot({ index, className, style }: HotspotCellProps) {
  const { data: slots } = useArenaParty()
  const { data: classNames } = useClassNames()
  const hero = slots?.[index] ?? null

  return (
    <div
      data-testid={`arena-slot-${index}`}
      data-arena-slot={index}
      {...dropPlace("expedition", index, hero?.id)}
      className={`${className} flex items-center justify-center border-2 border-posciel/40 bg-sadza/40 font-gothic`}
      style={style}
    >
      {hero ? (
        // kwadrat bohatera powiększony do pola
        <div className="scale-150">
          <HeroSquare
            key={hero.id}
            hero={hero}
            className={classNames?.get(hero.class_id)}
            from={{ list: "expedition", slot: index }}
          />
        </div>
      ) : (
        <span className="text-center text-base text-posciel/60 [text-shadow:0_1px_3px_rgba(11,11,13,0.95)]">
          Pole {index + 1}
        </span>
      )}
    </div>
  )
}

/**
 * Czerwony napis „Walcz” pod polami areny: kolejka do walki z pierwszym
 * wolnym graczem (bez porównywania siły). W kolejce: „Szukam przeciwnika…”
 * i „Anuluj”.
 */
export function FightButton() {
  const { data: slots } = useArenaParty()
  const party = slots?.filter((h) => h !== null) ?? []
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const { data: status } = useArenaStatus()
  const waiting = status?.status === "waiting"
  const [left, top, right] = [
    ARENA_SLOTS[0][0],
    ARENA_SLOTS[0][3] + 2,
    ARENA_SLOTS[ARENA_SLOTS.length - 1][2],
  ]

  const join = useMutation({
    mutationFn: async () => (await ArenaService.join()).data,
    onSuccess: (data) => queryClient.setQueryData(ARENA_STATUS_KEY, data),
    onError: (e) => showErrorToast(extractErrorMessage(e)),
  })
  const leave = useMutation({
    mutationFn: async () => (await ArenaService.leave()).data,
    onSuccess: (data) => queryClient.setQueryData(ARENA_STATUS_KEY, data),
  })

  const fight = () => {
    if (party.length === 0) {
      toast.error("Umieść na arenie co najmniej jednego bohatera")
      return
    }
    join.mutate()
  }

  return (
    <div
      className="absolute flex flex-col items-center"
      style={{ left: `${left}%`, top: `${top}%`, width: `${right - left}%` }}
    >
      {waiting ? (
        <div
          data-testid="arena-waiting"
          className="pointer-events-auto flex flex-col items-center gap-2 rounded-md bg-sadza/85 px-5 py-2 font-gothic"
        >
          <p className="animate-pulse text-2xl text-swieca">
            Szukam przeciwnika…
          </p>
          <button
            type="button"
            data-testid="arena-cancel"
            onClick={() => leave.mutate()}
            className="rounded-sm border border-posciel/60 px-4 py-0.5 text-base text-posciel transition-colors hover:bg-popiol"
          >
            Anuluj
          </button>
        </div>
      ) : (
        <button
          type="button"
          data-testid="fight-button"
          onClick={fight}
          disabled={join.isPending}
          className="pointer-events-auto font-gothic text-5xl tracking-widest text-[#c8231f] uppercase transition-[color,transform,text-shadow] [text-shadow:0_0_18px_rgba(158,27,30,0.9),0_2px_4px_rgba(11,11,13,1)] hover:scale-110 hover:text-[#ef3b33]"
        >
          Walcz
        </button>
      )}
    </div>
  )
}

/**
 * Walka na arenie, gdy serwer dobrał przeciwnika (status „matched”). Po
 * końcu walki wynik zostaje na ekranie, dopóki gracz go nie zamknie.
 * Wyjście ze strony areny w kolejce: gracz z niej wychodzi.
 */
export function ArenaBattle() {
  const { data: status } = useArenaStatus()
  const queryClient = useQueryClient()
  const [shown, setShown] = useState<number | null>(null)
  const matchId = status?.status === "matched" ? status.match_id : null

  useEffect(() => {
    if (matchId) setShown(matchId)
  }, [matchId])

  useEffect(
    () => () => {
      const now = queryClient.getQueryData<{ status: string }>(ARENA_STATUS_KEY)
      if (now?.status === "waiting") {
        void ArenaService.leave().then(() =>
          queryClient.invalidateQueries({ queryKey: ARENA_STATUS_KEY }),
        )
      }
    },
    [queryClient],
  )

  if (!shown) return null
  return (
    <ArenaFight
      key={shown}
      matchId={shown}
      onClose={() => {
        setShown(null)
        void queryClient.invalidateQueries({ queryKey: ARENA_STATUS_KEY })
        void queryClient.invalidateQueries({ queryKey: ["game"] })
      }}
    />
  )
}
