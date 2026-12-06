import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Lock } from "lucide-react"

import {
  type CharacterPublic,
  GameService,
  type PlayerPublic,
  type PricesPublic,
} from "@/client"
import { dropPlace } from "@/components/Arena/useHeroDrag"
import { HeroSquare, useClassNames } from "@/components/Heroes/HeroBar"
import type { HotspotCellProps } from "@/components/Inventory/InventoryCell"
import useCustomToast from "@/hooks/useCustomToast"
import { PLAYER_QUERY_KEY, usePlayer } from "@/hooks/usePlayer"
import { extractErrorMessage } from "@/utils"

/** Cennik gry z API (leczenie, odblokowanie miejsc). */
export function usePrices() {
  return useQuery({
    queryKey: ["game", "prices"],
    queryFn: async () => (await GameService.readPrices()).data,
    staleTime: Number.POSITIVE_INFINITY,
  })
}

/** Bohaterowie w budynku, po kolei: i-ty zajmuje miejsce i. */
export function useWardHeroes(building: Ward["building"]) {
  const player = usePlayer()
  return useQuery({
    queryKey: ["game", "lists", building, player.data?.id],
    enabled: player.isSuccess,
    queryFn: async (): Promise<CharacterPublic[]> =>
      (await GameService.readList({ path: { list_type: building } })).data,
  })
}

const gold = (amount: number) => amount.toLocaleString("pl-PL")

/** Budynek z miejscami na postacie: lecznica (łóżka) albo psychiatryk (cele). */
interface Ward {
  building: "infirmary" | "psychiatric"
  // prefiks data-testid: `${testId}-0`, `${testId}-price-0`
  testId: string
  // ile miejsc gracz ma odblokowanych
  capacity: (player: PlayerPublic) => number
  freeLabel: string
  // napis z ceną leczenia pod ramką
  price: (prices: PricesPublic) => string
}

/** Lecznica leczy tylko zdrowie: stała cena za całe leczenie. */
const INFIRMARY: Ward = {
  building: "infirmary",
  testId: "bed",
  capacity: (p) => p.infirmary_capacity,
  freeLabel: "Wolne łóżko",
  price: (prices) => `${gold(prices.heal_health_cost)} złota`,
}

/** Psychiatryk leczy tylko psychikę: stała cena za całe leczenie. */
const PSYCHIATRIC: Ward = {
  building: "psychiatric",
  testId: "cell",
  capacity: (p) => p.psychiatric_capacity,
  freeLabel: "Wolna cela",
  price: (prices) => `${gold(prices.heal_psyche_cost)} złota`,
}

export const BedCell = (props: HotspotCellProps) => (
  <WardCell ward={INFIRMARY} {...props} />
)
export const AsylumCell = (props: HotspotCellProps) => (
  <WardCell ward={PSYCHIATRIC} {...props} />
)

/**
 * Miejsce na postać w lecznicy albo psychiatryku (tu trafią postacie na
 * leczeniu). Pierwsze miejsca są odblokowane (tyle, ile wynosi pojemność
 * budynku gracza), pozostałe zablokowane z ceną odblokowania. Pod miejscem:
 * cena leczenia.
 */
function WardCell({
  ward,
  index,
  rect,
  className,
  style,
}: HotspotCellProps & { ward: Ward }) {
  const { data: player } = usePlayer()
  const { data: prices } = usePrices()
  const { data: heroes } = useWardHeroes(ward.building)
  const { data: classNames } = useClassNames()
  if (!player || !prices) return null

  const capacity = ward.capacity(player)
  const unlocked = index < capacity
  // koszt przejścia z pojemności index na index + 1
  const unlockCost = prices.building_capacity_upgrade_costs[index - 1]
  const [left, , right, bottom] = rect
  const hero = unlocked ? (heroes?.[index] ?? null) : null

  return (
    <>
      <div
        data-testid={`${ward.testId}-${index}`}
        data-locked={unlocked ? undefined : "true"}
        {...(unlocked ? dropPlace(ward.building, index, hero?.id) : {})}
        className={`${className} flex flex-col items-center justify-center gap-1.5 border-2 p-2 text-center font-gothic ${
          unlocked
            ? "border-posciel/30"
            : "border-popiol/60 bg-sadza/70 backdrop-blur-[2px]"
        }`}
        style={style}
      >
        {hero ? (
          <div className="scale-150">
            <HeroSquare
              key={hero.id}
              hero={hero}
              className={classNames?.get(hero.class_id)}
              from={{ list: ward.building, slot: index }}
            />
          </div>
        ) : unlocked ? (
          <span className="text-lg tracking-wide text-posciel/70 [text-shadow:0_1px_3px_rgba(11,11,13,0.95)]">
            {ward.freeLabel}
          </span>
        ) : (
          <LockedPlace
            building={ward.building}
            cost={unlockCost}
            // odblokować można tylko kolejne miejsce
            next={index === capacity}
          />
        )}
      </div>
      {/* cena leczenia pod ramką */}
      <p
        data-testid={`${ward.testId}-price-${index}`}
        className="pointer-events-none absolute text-center font-gothic text-sm leading-tight text-posciel [text-shadow:0_1px_3px_rgba(11,11,13,0.95)] md:text-base"
        style={{
          left: `${left}%`,
          top: `${bottom + 1}%`,
          width: `${right - left}%`,
        }}
      >
        <span className="text-swieca">Cena leczenia:</span> {ward.price(prices)}
      </p>
    </>
  )
}

function LockedPlace({
  building,
  cost,
  next,
}: {
  building: Ward["building"]
  cost: number
  next: boolean
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const unlock = useMutation({
    mutationFn: async () =>
      (
        await GameService.upgradeBuilding({
          path: { building },
        })
      ).data,
    onSuccess: (player) => queryClient.setQueryData(PLAYER_QUERY_KEY, player),
    onError: (error) => showErrorToast(extractErrorMessage(error)),
  })

  return (
    <>
      <Lock className="size-6 text-popiol" aria-hidden />
      <p className="text-base leading-snug text-posciel">
        Zapłać <span className="text-swieca">{gold(cost)} złota</span>, aby
        odblokować to miejsce
      </p>
      {next ? (
        <button
          type="button"
          onClick={() => unlock.mutate()}
          disabled={unlock.isPending}
          className="rounded-sm border border-popiol bg-ostrzezenie px-4 py-1 text-base tracking-wide text-posciel transition-colors hover:bg-swieca disabled:opacity-60"
        >
          Odblokuj
        </button>
      ) : (
        <p className="text-sm text-posciel/60">
          Najpierw odblokuj poprzednie miejsce
        </p>
      )}
    </>
  )
}
