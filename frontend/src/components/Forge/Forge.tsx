import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Anvil, Shield, Sword } from "lucide-react"
import { toast } from "sonner"

import { type CharacterPublic, GameService, type PlayerPublic } from "@/client"
import { useExpedition } from "@/components/Arena/Expedition"
import {
  HeroSquare,
  useClassNames,
  useHeroes,
} from "@/components/Heroes/HeroBar"
import type { HotspotCellProps } from "@/components/Inventory/InventoryCell"
import { usePrices } from "@/components/Wards/WardCell"
import useCustomToast from "@/hooks/useCustomToast"
import { PLAYER_QUERY_KEY, usePlayer } from "@/hooks/usePlayer"
import { extractErrorMessage } from "@/utils"
import { setForgeHero, useForgeHero } from "./forgeStore"

/** Bohater na kowadle (z drużyny) albo null. */
export function useAnvilHero(): CharacterPublic | null {
  const id = useForgeHero()
  const { data: heroes } = useHeroes()
  return heroes?.find((h) => h.id === id) ?? null
}

/**
 * Miejsca w kuźni (FORGE_PLACES w lib/art.ts): 0 ramka broni (z lewej),
 * 1 pole na bohatera (kowadło), 2 ramka pancerza (z prawej).
 */
export function ForgeCell(props: HotspotCellProps) {
  if (props.index === 1) return <AnvilSlot {...props} />
  return <GearFrame part={props.index === 0 ? "weapon" : "armor"} {...props} />
}

/** Pole na bohatera na kowadle: przeciągnij bohatera z paska. */
function AnvilSlot({ className, style }: HotspotCellProps) {
  const hero = useAnvilHero()
  const { data: classNames } = useClassNames()

  return (
    <div
      data-testid="forge-slot"
      // upuszczenie bohatera tutaj: kładzie go na kowadle (useHeroDrag)
      data-drop-list="forge"
      data-drop-slot={0}
      data-hero={hero?.id}
      className={`${className} flex items-center justify-center border-2 border-posciel/40 bg-sadza/40 font-gothic`}
      style={style}
    >
      {hero ? (
        <div className="scale-150">
          <HeroSquare
            key={hero.id}
            hero={hero}
            className={classNames?.get(hero.class_id)}
            from={{ list: "forge" }}
          />
        </div>
      ) : (
        <span className="px-2 text-center text-base text-posciel/70 [text-shadow:0_1px_3px_rgba(11,11,13,0.95)]">
          Połóż bohatera
        </span>
      )}
    </div>
  )
}

const PARTS = {
  weapon: {
    title: "Broń",
    icon: Sword,
    field: "weapon_level",
    // premia za poziom: obrażenia w procentach
    bonus: (level: number, per: number) =>
      `+${Math.round(per * 100 * (level - 1))}% obrażeń`,
  },
  armor: {
    title: "Pancerz",
    icon: Shield,
    field: "armor_level",
    bonus: (level: number, per: number) => `+${per * (level - 1)} obrony`,
  },
} as const

const gold = (amount: number) => amount.toLocaleString("pl-PL")

/** Ramka ulepszania broni albo pancerza bohatera z kowadła. */
function GearFrame({
  part,
  className,
  style,
}: HotspotCellProps & { part: "weapon" | "armor" }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const hero = useAnvilHero()
  const { data: player } = usePlayer()
  const { data: prices } = usePrices()
  const { data: expedition } = useExpedition()
  const info = PARTS[part]
  const Icon = info.icon

  const upgrade = useMutation({
    mutationFn: async (id: number) =>
      (
        await GameService.upgradeGear({
          path: { character_id: id },
          body: { part },
        })
      ).data,
    onSuccess: (updated, _id) => {
      // bohater z nowym poziomem od razu we wszystkich listach
      queryClient.setQueriesData<CharacterPublic[]>(
        { queryKey: ["game", "lists"] },
        (list) =>
          Array.isArray(list)
            ? list.map((h) => (h?.id === updated.id ? updated : h))
            : list,
      )
      const cost = prices?.gear_upgrade_costs[updated[info.field] - 2] ?? 0
      queryClient.setQueryData<PlayerPublic>(PLAYER_QUERY_KEY, (p) =>
        p ? { ...p, gold: p.gold - cost } : p,
      )
      toast(
        `${updated.name}: ${info.title.toLowerCase()} na poziomie ${updated[info.field]}`,
      )
    },
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: () => {
      for (const key of ["lists", "character", "combat-stats"])
        queryClient.invalidateQueries({ queryKey: ["game", key] })
      queryClient.invalidateQueries({ queryKey: PLAYER_QUERY_KEY })
    },
  })

  const ready = hero && prices && player
  const level = hero ? hero[info.field] : 0
  const max = prices?.max_gear_level ?? 3
  const maxed = level >= max
  const cost = prices?.gear_upgrade_costs[level - 1] ?? 0
  const per =
    part === "weapon"
      ? (prices?.weapon_damage_bonus_per_level ?? 0)
      : (prices?.armor_defense_bonus_per_level ?? 0)
  const tooPoor = !!ready && !maxed && player.gold < cost
  const away = !!expedition
  const blocked = away
    ? "Podczas wyprawy kowal nie pracuje"
    : tooPoor
      ? "Za mało złota"
      : null

  return (
    <div
      data-testid={`forge-${part}`}
      data-level={hero ? level : undefined}
      // bez podświetlenia ramki po najechaniu (tylko pole na bohatera)
      className={`${className.replace("hover:bg-posciel/10", "")} flex flex-col overflow-hidden border border-popiol/70 bg-sadza/85 font-gothic text-posciel shadow-lg`}
      style={style}
    >
      <header className="flex items-center gap-2 border-b border-popiol/60 px-4 py-2.5">
        <Icon className="size-6 text-swieca" aria-hidden />
        <h2 className="text-2xl text-swieca">{info.title}</h2>
      </header>
      {!ready ? (
        <div
          data-testid={`forge-${part}-empty`}
          className="flex flex-1 flex-col items-center justify-center gap-2 p-4 text-center text-posciel/70"
        >
          <Anvil className="size-10 text-posciel/40" aria-hidden />
          Połóż bohatera na kowadle, żeby ulepszyć{" "}
          {part === "weapon" ? "jego broń" : "jego pancerz"}.
        </div>
      ) : (
        <>
          <div className="flex flex-1 flex-col items-center justify-center gap-3 p-4 text-center">
            <p className="text-lg">{hero.name}</p>
            <p data-testid={`forge-${part}-level`} className="text-xl">
              Poziom {level} z {max}
            </p>
            <div className="flex gap-1.5" aria-hidden>
              {Array.from({ length: max }, (_, i) => (
                <span
                  key={i}
                  className={`h-2 w-10 rounded-full ${i < level ? "bg-swieca" : "bg-popiol"}`}
                />
              ))}
            </div>
            <p
              data-testid={`forge-${part}-bonus`}
              className="text-base text-posciel/80"
            >
              {info.bonus(level, per)}
              {!maxed && (
                <>
                  {" → "}
                  <span className="text-swieca">
                    {info.bonus(level + 1, per)}
                  </span>
                </>
              )}
            </p>
          </div>
          {!maxed && blocked && (
            <p
              data-testid={`forge-${part}-blocked`}
              className="border-t border-popiol/60 px-3 py-1 text-xs text-[#e2675c]"
            >
              {blocked}
            </p>
          )}
          <footer className="flex items-center justify-between gap-3 border-t border-swieca/40 bg-sadza/80 px-3 py-2.5">
            {maxed ? (
              <p
                data-testid={`forge-${part}-price`}
                className="text-base text-posciel/70"
              >
                Najwyższy poziom
              </p>
            ) : (
              <>
                <p data-testid={`forge-${part}-price`} className="text-base">
                  <span className="text-posciel/70">Cena:</span>{" "}
                  <span className={tooPoor ? "text-[#e2675c]" : "text-swieca"}>
                    {gold(cost)} złota
                  </span>
                </p>
                <button
                  type="button"
                  data-testid={`forge-${part}-button`}
                  onClick={() => upgrade.mutate(hero.id)}
                  disabled={!!blocked || upgrade.isPending}
                  className="rounded-sm border border-popiol bg-ostrzezenie px-4 py-1 text-base tracking-wide text-posciel transition-colors hover:bg-swieca disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-ostrzezenie"
                >
                  Ulepsz
                </button>
              </>
            )}
          </footer>
        </>
      )}
    </div>
  )
}

/** Po wyjściu z kuźni bohater z kowadła wraca na pasek. */
export function leaveForge() {
  setForgeHero(null)
}
