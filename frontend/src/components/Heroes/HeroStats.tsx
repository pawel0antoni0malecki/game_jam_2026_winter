import { useQuery } from "@tanstack/react-query"

import { type CharacterPublic, GameService } from "@/client"
import {
  ArtifactPicture,
  useInventoryArtifacts,
} from "@/components/Inventory/InventoryCell"

// maksima z backendu (config.py): zdrowie, psychika, mana, obrona
const MAX_STAT = 100
const MAX_DEFENSE = 75

const number = (n: number) =>
  n.toLocaleString("pl-PL", { maximumFractionDigits: 1 })
// mnożnik jako zmiana procentowa: 1.15 -> +15%, 1 -> 0%
const percent = (mult: number) => {
  const p = Math.round((mult - 1) * 100)
  return p > 0 ? `+${p}%` : p < 0 ? `−${-p}%` : "0%"
}

/**
 * Statystyki bohatera w dymku: zdrowie, psychika, mana (paski), poziom
 * i doświadczenie, statystyki bojowe (z bronią, pancerzem, psychiką
 * i artefaktem), sprzęt i artefakt. Pobierane dopiero po najechaniu.
 */
export function HeroStats({
  hero,
  className,
}: {
  hero: CharacterPublic
  className: string | undefined
}) {
  // klucz z polami, od których zależą statystyki: po zmianie liczone od nowa
  const key = [
    hero.id,
    hero.level,
    hero.psyche,
    hero.weapon_level,
    hero.armor_level,
    hero.artifact_id,
  ]
  const combat = useQuery({
    queryKey: ["game", "combat-stats", ...key],
    queryFn: async () =>
      (
        await GameService.readCombatStats({
          path: { character_id: hero.id },
        })
      ).data,
  })
  const details = useQuery({
    queryKey: ["game", "character", ...key],
    queryFn: async () =>
      (await GameService.readCharacter({ path: { character_id: hero.id } }))
        .data,
  })
  const stats = combat.data
  const artifact = details.data?.artifact
  // założony artefakt z listy artefaktów gracza (z grafiką; zmiana od razu
  // po przeciągnięciu, przed odpowiedzią serwera)
  const { data: artifacts } = useInventoryArtifacts()
  const worn = artifacts?.find((a) => a.character_id === hero.id)

  return (
    <div data-testid="hero-stats" className="w-60 space-y-2 font-gothic">
      <div>
        <p className="text-lg leading-tight text-swieca">{hero.name}</p>
        <p className="text-sm text-posciel/80">
          {className ?? "Bohater"}, poziom {hero.level} · doświadczenie{" "}
          {number(hero.xp)}
        </p>
      </div>

      <div className="space-y-1">
        <Bar label="Zdrowie" value={hero.health} color="bg-[#b8322c]" />
        <Bar label="Psychika" value={hero.psyche} color="bg-szept" />
        {hero.mana !== null && (
          <Bar label="Mana" value={hero.mana} color="bg-[#4f6fb8]" />
        )}
      </div>

      <dl className="grid grid-cols-2 gap-x-4 border-t border-popiol/60 pt-2 text-sm">
        {stats ? (
          <>
            <Stat label="Atak" value={number(stats.attack)} />
            <Stat label="Celność" value={`${number(stats.accuracy)}%`} />
            <Stat
              label="Obrona"
              value={`${number(stats.defense)}/${MAX_DEFENSE}`}
            />
            <Stat label="Szybkość" value={number(stats.speed)} />
            <Stat label="Obrażenia" value={percent(stats.damage_dealt_mult)} />
            <Stat
              label="Otrzymywane"
              value={percent(stats.damage_taken_mult)}
              harmful={stats.damage_taken_mult > 1}
            />
            {stats.reflect_damage > 0 && (
              <Stat
                label="Odbicie"
                value={`${Math.round(stats.reflect_damage * 100)}%`}
              />
            )}
          </>
        ) : (
          <p className="col-span-2 text-posciel/60">Wczytywanie statystyk…</p>
        )}
      </dl>

      <dl className="grid grid-cols-2 gap-x-4 border-t border-popiol/60 pt-2 text-sm">
        <Stat label="Broń" value={`poziom ${hero.weapon_level}`} />
        <Stat label="Pancerz" value={`poziom ${hero.armor_level}`} />
      </dl>

      {/* miejsce na artefakt: przeciągnij artefakt z ekwipunku na bohatera */}
      <div className="flex items-center gap-3 border-t border-popiol/60 pt-2">
        <div
          data-testid="hero-artifact-slot"
          data-artifact={worn?.definition.id}
          className={`relative size-14 shrink-0 rounded-md border-2 bg-sadza/80 ${
            worn ? "border-swieca/70" : "border-dashed border-popiol"
          }`}
        >
          {worn && <ArtifactPicture info={worn} />}
        </div>
        <div className="min-w-0 text-sm">
          <p className="text-posciel/70">Artefakt</p>
          <p data-testid="hero-artifact" className="text-swieca">
            {worn?.definition.name ??
              artifact?.name ??
              (hero.artifact_id ? "…" : "brak")}
          </p>
          {!hero.artifact_id && (
            <p className="text-xs leading-snug text-posciel/60">
              Przeciągnij artefakt z ekwipunku na bohatera
            </p>
          )}
        </div>
      </div>
    </div>
  )
}

export function Bar({
  label,
  value,
  color,
}: {
  label: string
  value: number
  color: string
}) {
  return (
    <div data-testid={`hero-bar-${label.toLowerCase()}`}>
      <div className="flex justify-between text-sm">
        <span className="text-posciel/70">{label}</span>
        <span>
          {value}/{MAX_STAT}
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-popiol/70">
        <div
          className={`h-full rounded-full ${color}`}
          style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
        />
      </div>
    </div>
  )
}

export function Stat({
  label,
  value,
  harmful = false,
}: {
  label: string
  value: string
  harmful?: boolean
}) {
  return (
    <div className="flex justify-between">
      <dt className="text-posciel/70">{label}</dt>
      <dd className={harmful ? "text-[#e2675c]" : undefined}>{value}</dd>
    </div>
  )
}
