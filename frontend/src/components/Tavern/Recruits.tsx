import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Beer } from "lucide-react"
import { type PointerEvent, useRef, type WheelEvent } from "react"
import { toast } from "sonner"

import { type CharacterPublic, GameService } from "@/client"
import {
  HeroIcon,
  MAX_HEROES,
  useClassNames,
} from "@/components/Heroes/HeroBar"
import { Bar, Stat } from "@/components/Heroes/HeroStats"
import { usePrices } from "@/components/Wards/WardCell"
import useCustomToast from "@/hooks/useCustomToast"
import { PLAYER_QUERY_KEY, usePlayer } from "@/hooks/usePlayer"
import { extractErrorMessage } from "@/utils"

const gold = (n: number) => n.toLocaleString("pl-PL")
const stat = (n: number) =>
  n.toLocaleString("pl-PL", { maximumFractionDigits: 1 })

/** Lista postaci gracza (ta sama pamięć podręczna co pasek bohaterów). */
function useList(list: "recruitment" | "active") {
  const player = usePlayer()
  return useQuery({
    queryKey: ["game", "lists", list, player.data?.id],
    enabled: player.isSuccess,
    queryFn: async () =>
      (await GameService.readList({ path: { list_type: list } })).data,
  })
}

/**
 * Karczma: przewijana lista kart (jak CV) z postaciami do zwerbowania.
 * Na każdej karcie: portret, klasa i poziom, zdrowie / psychika / mana,
 * statystyki bojowe, umiejętności, a na dole cena werbunku i przycisk.
 */
export function Recruits() {
  const { data: recruits, isSuccess } = useList("recruitment")
  const scroll = useRef<HTMLDivElement>(null)

  // kółko myszy (w pionie) przesuwa listę w bok; nad przewijanymi
  // umiejętnościami karty kółko przewija je, póki mają dokąd
  const onWheel = (e: WheelEvent<HTMLDivElement>) => {
    const list = scroll.current
    if (!list || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return
    const inner = (e.target as HTMLElement).closest<HTMLElement>(
      "[data-vscroll]",
    )
    if (inner) {
      const canScroll =
        e.deltaY > 0
          ? inner.scrollTop + inner.clientHeight < inner.scrollHeight - 1
          : inner.scrollTop > 0
      if (canScroll) return
    }
    list.scrollLeft += e.deltaY
  }

  // przeciąganie myszą po liście przesuwa ją w bok (nie na przyciskach)
  const grab = useRef<{ x: number; left: number } | null>(null)
  const drag = {
    onPointerDown: (e: PointerEvent<HTMLDivElement>) => {
      if (
        e.button !== 0 ||
        e.pointerType !== "mouse" ||
        (e.target as HTMLElement).closest("button, a")
      )
        return
      grab.current = { x: e.clientX, left: scroll.current?.scrollLeft ?? 0 }
    },
    onPointerMove: (e: PointerEvent<HTMLDivElement>) => {
      if (!grab.current || !scroll.current) return
      scroll.current.scrollLeft =
        grab.current.left - (e.clientX - grab.current.x)
    },
    onPointerUp: () => {
      grab.current = null
    },
    onPointerLeave: () => {
      grab.current = null
    },
  }

  return (
    <section
      data-testid="recruits"
      aria-label="Postacie do zwerbowania"
      className="flex h-[calc(100svh-16rem)] min-h-96 w-full flex-col rounded-xl border border-popiol/70 bg-sadza/85 font-gothic text-posciel"
    >
      <header className="border-b border-popiol/60 px-5 py-3">
        <h1 className="text-2xl text-swieca">Do zwerbowania</h1>
        <p className="text-sm text-posciel/70">
          Najemnicy czekający w karczmie
          {recruits ? ` · ${recruits.length}` : ""}
        </p>
      </header>
      {/* karty obok siebie, przewijane w bok: kółkiem myszy, przeciąganiem
          albo paskiem przewijania */}
      <div
        data-testid="recruits-scroll"
        ref={scroll}
        onWheel={onWheel}
        {...drag}
        className="flex min-h-0 flex-1 cursor-grab select-none gap-4 overflow-x-auto overflow-y-hidden overscroll-x-contain p-4 active:cursor-grabbing"
      >
        {isSuccess && recruits.length === 0 && (
          <p
            data-testid="recruits-empty"
            className="m-auto py-8 text-center text-posciel/70"
          >
            Karczma jest pusta. Nowi najemnicy przyjdą po wyprawie.
          </p>
        )}
        {recruits?.map((hero) => (
          <RecruitCard key={hero.id} hero={hero} />
        ))}
        {/* ostatnia karta: rozbudowa karczmy */}
        {isSuccess && <TavernUpgradeCard />}
      </div>
    </section>
  )
}

function RecruitCard({ hero }: { hero: CharacterPublic }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const { data: player } = usePlayer()
  const { data: prices } = usePrices()
  const { data: party } = useList("active")
  const { data: classNames } = useClassNames()
  const details = useQuery({
    queryKey: ["game", "character", hero.id, "recruit"],
    queryFn: async () =>
      (await GameService.readCharacter({ path: { character_id: hero.id } }))
        .data,
  })
  const combat = useQuery({
    queryKey: ["game", "combat-stats", hero.id, "recruit"],
    queryFn: async () =>
      (
        await GameService.readCombatStats({
          path: { character_id: hero.id },
        })
      ).data,
  })

  const recruit = useMutation({
    mutationFn: () => GameService.recruit({ path: { character_id: hero.id } }),
    onSuccess: () => toast(`${hero.name} dołącza do drużyny`),
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["game", "lists"] })
      queryClient.invalidateQueries({ queryKey: PLAYER_QUERY_KEY })
    },
  })

  const cost = prices?.recruitment_cost
  const tooPoor = cost !== undefined && (player?.gold ?? 0) < cost
  const full = (party?.length ?? 0) >= MAX_HEROES
  const blocked = tooPoor || full || recruit.isPending
  const stats = combat.data
  const className = classNames?.get(hero.class_id) ?? "Najemnik"

  return (
    <article
      data-testid="recruit-card"
      data-hero={hero.id}
      className="flex h-full w-80 shrink-0 flex-col overflow-hidden rounded-lg border border-popiol bg-[#141318] shadow-lg"
    >
      <div className="flex gap-3 p-3">
        <div className="relative size-20 shrink-0 overflow-hidden rounded-md border-2 border-popiol bg-sadza">
          <HeroIcon hero={hero} />
        </div>
        <div className="min-w-0 flex-1">
          <p
            data-testid="recruit-name"
            className="truncate text-xl text-swieca"
          >
            {hero.name}
          </p>
          <p data-testid="recruit-class" className="text-sm text-posciel/80">
            {className}, poziom {hero.level}
          </p>
          <div className="mt-1.5 space-y-1">
            <Bar label="Zdrowie" value={hero.health} color="bg-[#b8322c]" />
            <Bar label="Psychika" value={hero.psyche} color="bg-szept" />
            {hero.mana !== null && (
              <Bar label="Mana" value={hero.mana} color="bg-[#4f6fb8]" />
            )}
          </div>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-x-4 border-t border-popiol/60 px-3 py-2 text-sm">
        {stats ? (
          <>
            <Stat label="Atak" value={stat(stats.attack)} />
            <Stat label="Celność" value={`${stat(stats.accuracy)}%`} />
            <Stat label="Obrona" value={`${stat(stats.defense)}/75`} />
            <Stat label="Szybkość" value={stat(stats.speed)} />
          </>
        ) : (
          <p className="col-span-2 text-posciel/60">Wczytywanie statystyk…</p>
        )}
      </dl>

      {/* umiejętności przewijane w pionie, gdy karta jest niska */}
      <div
        data-vscroll
        className="min-h-0 flex-1 cursor-auto overflow-y-auto border-t border-popiol/60 px-3 py-2"
      >
        <p className="text-sm text-swieca">Umiejętności</p>
        <ul data-testid="recruit-skills" className="mt-1 space-y-1 text-sm">
          {details.data?.skills.map((skill) => (
            <li key={skill.id}>
              <span className="text-posciel">{skill.name}</span>
              <span className="block text-xs leading-snug text-posciel/60">
                {skill.description}
              </span>
            </li>
          )) ?? <li className="text-posciel/60">…</li>}
        </ul>
      </div>

      {(tooPoor || full) && (
        <p
          data-testid="recruit-blocked"
          className="border-t border-popiol/60 px-3 py-1 text-xs text-[#e2675c]"
        >
          {full ? `Drużyna jest pełna (${MAX_HEROES})` : "Za mało złota"}
        </p>
      )}
      {/* na dole karty: cena werbunku */}
      <footer className="flex items-center justify-between gap-3 border-t border-swieca/40 bg-sadza/80 px-3 py-2.5">
        <p data-testid="recruit-price" className="text-base">
          <span className="text-posciel/70">Cena werbunku:</span>{" "}
          <span className={tooPoor ? "text-[#e2675c]" : "text-swieca"}>
            {cost !== undefined ? `${gold(cost)} złota` : "…"}
          </span>
        </p>
        <button
          type="button"
          data-testid="recruit-button"
          onClick={() => recruit.mutate()}
          disabled={blocked}
          title={
            tooPoor
              ? "Za mało złota"
              : full
                ? `Drużyna jest pełna (${MAX_HEROES})`
                : undefined
          }
          className="rounded-sm border border-popiol bg-ostrzezenie px-4 py-1 text-base tracking-wide text-posciel transition-colors hover:bg-swieca disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-ostrzezenie"
        >
          Zwerbuj
        </button>
      </footer>
    </article>
  )
}

/**
 * Ostatnia karta listy: rozbudowa karczmy. Wyższy poziom to więcej
 * najemników do wyboru (nowi przychodzą od razu po rozbudowie).
 */
function TavernUpgradeCard() {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const { data: player } = usePlayer()
  const { data: prices } = usePrices()

  const upgrade = useMutation({
    mutationFn: async () =>
      (await GameService.upgradeBuilding({ path: { building: "tavern" } }))
        .data,
    onSuccess: (updated) => {
      queryClient.setQueryData(PLAYER_QUERY_KEY, updated)
      toast(`Karczma rozbudowana do poziomu ${updated.tavern_level}`)
    },
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["game", "lists"] })
      queryClient.invalidateQueries({ queryKey: PLAYER_QUERY_KEY })
    },
  })

  if (!player || !prices) return null
  const level = player.tavern_level
  const maxLevel = prices.tavern_limits.length
  const maxed = level >= maxLevel
  const now = prices.tavern_limits[level - 1]
  const next = prices.tavern_limits[level]
  const cost = prices.tavern_upgrade_costs[level - 1]
  const tooPoor = !maxed && player.gold < cost

  return (
    <article
      data-testid="tavern-upgrade-card"
      data-level={level}
      className="flex h-full w-80 shrink-0 flex-col overflow-hidden rounded-lg border border-dashed border-swieca/60 bg-[#141318] shadow-lg"
    >
      <div className="flex flex-1 flex-col items-center justify-center gap-3 p-5 text-center">
        <Beer className="size-14 text-swieca" aria-hidden />
        <p className="text-2xl text-swieca">Rozbudowa karczmy</p>
        <p data-testid="tavern-level" className="text-lg">
          Poziom {level} z {maxLevel}
        </p>
        {/* poziomy karczmy: zapełnione do bieżącego */}
        <div className="flex gap-1.5" aria-hidden>
          {prices.tavern_limits.map((_, i) => (
            <span
              key={i}
              className={`h-2 w-10 rounded-full ${i < level ? "bg-swieca" : "bg-popiol"}`}
            />
          ))}
        </div>
        <p data-testid="tavern-slots" className="text-base text-posciel/80">
          {maxed ? (
            <>Najemników do wyboru: {now}</>
          ) : (
            <>
              Najemników do wyboru: {now} →{" "}
              <span className="text-swieca">{next}</span>
            </>
          )}
        </p>
        <p className="text-sm text-posciel/60">
          {maxed
            ? "Karczma jest w pełni rozbudowana."
            : "Po rozbudowie nowi najemnicy przychodzą od razu."}
        </p>
      </div>
      {!maxed && tooPoor && (
        <p
          data-testid="tavern-upgrade-blocked"
          className="border-t border-popiol/60 px-3 py-1 text-xs text-[#e2675c]"
        >
          Za mało złota
        </p>
      )}
      <footer className="flex items-center justify-between gap-3 border-t border-swieca/40 bg-sadza/80 px-3 py-2.5">
        {maxed ? (
          <p
            data-testid="tavern-upgrade-price"
            className="text-base text-posciel/70"
          >
            Najwyższy poziom
          </p>
        ) : (
          <>
            <p data-testid="tavern-upgrade-price" className="text-base">
              <span className="text-posciel/70">Cena rozbudowy:</span>{" "}
              <span className={tooPoor ? "text-[#e2675c]" : "text-swieca"}>
                {gold(cost)} złota
              </span>
            </p>
            <button
              type="button"
              data-testid="tavern-upgrade-button"
              onClick={() => upgrade.mutate()}
              disabled={tooPoor || upgrade.isPending}
              className="rounded-sm border border-popiol bg-ostrzezenie px-4 py-1 text-base tracking-wide text-posciel transition-colors hover:bg-swieca disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-ostrzezenie"
            >
              Rozbuduj
            </button>
          </>
        )}
      </footer>
    </article>
  )
}
