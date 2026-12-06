import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { toast } from "sonner"

import { type CharacterPublic, GameService, type SkillPublic } from "@/client"
import { useArenaParty } from "@/components/Arena/Arena"
import { silhouetteImage, useClassNames } from "@/components/Heroes/HeroBar"
import { Bar, Stat } from "@/components/Heroes/HeroStats"
import {
  BASIC_ATTACK,
  cooldownLeft,
  type EnemyUnit,
  type FightState,
  type HeroPlan,
  heroArmor,
  parseEffects,
} from "@/lib/combat"
import { canTarget, isPassive, type Side } from "@/lib/targeting"
import { type Highlight, useClassDefense } from "./useRoomFight"

const number = (n: number) =>
  n.toLocaleString("pl-PL", { maximumFractionDigits: 1 })
const percent = (mult: number) => {
  const p = Math.round((mult - 1) * 100)
  return p > 0 ? `+${p}%` : p < 0 ? `−${-p}%` : "0%"
}

/** Drużyna wyprawy w kolejności pól 1-4 (bez pustych pól). */
export function useRoomParty(): CharacterPublic[] {
  const { data: slots } = useArenaParty()
  return slots?.filter((h): h is CharacterPublic => h !== null) ?? []
}

// --- celowanie umiejętnościami ------------------------------------------------------

/** Atak podstawowy jako umiejętność do kliknięcia (każdy bohater). */
export const basicAttack = (hero: CharacterPublic): SkillPublic => ({
  ...BASIC_ATTACK,
  class_id: hero.class_id,
  description: "Zwykły cios bronią w jednego wroga. Bez odnowienia.",
})

/** Sterowanie walką z useRoomFight: ruch bohatera i czy może działać. */
export interface FightControl {
  act: (heroId: number, plan: HeroPlan) => boolean
  canAct: (heroId: number) => boolean
  fight: FightState | null
}

/**
 * Celowanie w pokoju: wybrany bohater (jego karta w ramce) i podświetlona
 * umiejętność czekająca na cel. Kliknięcie celu: bohater od razu działa
 * (do końca tury już nie), a wybór przechodzi na następnego, który może.
 */
export function useRoomTargeting(
  party: CharacterPublic[],
  control?: FightControl,
) {
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [armed, setArmed] = useState<SkillPublic | null>(null)
  // domyślnie pierwszy bohater drużyny
  const selected = party.find((h) => h.id === selectedId) ?? party[0] ?? null

  const selectHero = (id: number) => {
    setSelectedId(id)
    setArmed(null)
  }
  /** Kliknięcie umiejętności: podświetla ją; drugie kliknięcie gasi. */
  const toggleSkill = (skill: SkillPublic) => {
    if (isPassive(skill)) return
    if (selected && control && !control.canAct(selected.id)) return
    setArmed((now) => (now?.id === skill.id ? null : skill))
  }
  const cancel = () => setArmed(null)
  /**
   * Cel wybrany: ruch bohatera od razu. Bez podświetlonej umiejętności
   * kliknięcie wroga to atak podstawowy. Zwraca nazwę akcji albo null
   * (cel niedozwolony albo bohater nie może teraz działać).
   */
  const pick = (target: { id: number; side: Side; name: string }) => {
    if (!selected || !control) return null
    const skill =
      armed ?? (target.side === "enemy" ? basicAttack(selected) : null)
    if (!skill) return null
    if (!canTarget(skill, selected.id, target)) return null
    if (!control.canAct(selected.id)) return null
    const done = control.act(selected.id, {
      skillId: skill.id === 0 ? null : skill.id,
      target: target.side === "enemy" ? `e${target.id}` : target.id,
    })
    if (!done) return null
    setArmed(null)
    // następny bohater, który w tej turze jeszcze nie działał
    const acted = new Set([...(control.fight?.acted ?? []), selected.id])
    const next = party.find(
      (h) =>
        !acted.has(h.id) && (control.fight?.heroes[h.id]?.stunned ?? 0) <= 0,
    )
    if (next) setSelectedId(next.id)
    return skill
  }
  return { selected, armed, selectHero, toggleSkill, cancel, pick, control }
}

export type RoomTargeting = ReturnType<typeof useRoomTargeting>

/** Szczegóły bohatera (umiejętności, artefakt) i statystyki bojowe. */
function useHeroDetails(hero: CharacterPublic) {
  const key = [
    hero.id,
    hero.level,
    hero.psyche,
    hero.weapon_level,
    hero.armor_level,
    hero.artifact_id,
  ]
  const details = useQuery({
    queryKey: ["game", "character", ...key],
    queryFn: async () =>
      (await GameService.readCharacter({ path: { character_id: hero.id } }))
        .data,
  })
  const combat = useQuery({
    queryKey: ["game", "combat-stats", ...key],
    queryFn: async () =>
      (
        await GameService.readCombatStats({
          path: { character_id: hero.id },
        })
      ).data,
  })
  return { details: details.data, stats: combat.data }
}

// podświetlenie ruchu: złoto: kto działa, czerwień: kto obrywa
const ACTIVE_RING = "shadow-[0_0_0_4px_#e0b34a,0_0_30px_rgba(224,179,74,0.75)]"
const HIT_RING = "shadow-[0_0_0_4px_#d02a22,0_0_30px_rgba(208,42,34,0.75)]"

/** Wynik kliknięcia celu: komunikat, gdy cel niedozwolony. */
function reportPick(
  targeting: RoomTargeting,
  target: { id: number; side: Side; name: string },
) {
  const { selected, armed, pick, control } = targeting
  if (selected && control && !control.canAct(selected.id)) {
    toast.error(
      control.fight?.phase === "enemies"
        ? "Teraz ruch wrogów"
        : `${selected.name} wykonał już ruch w tej turze`,
    )
    return
  }
  if (!pick(target) && armed)
    toast.error(
      `${armed.name}: cel to ${TARGETS[armed.target] ?? armed.target}`,
    )
}

/**
 * Sylwetki drużyny na podłodze pokoju walki (od lewej pola 1-4), pod każdą
 * imię, pasek zdrowia i psychiki (u maga też many). Kliknięcie: wybór
 * bohatera, a gdy świeci się umiejętność, cel ruchu.
 */
export function RoomStage({
  party,
  targeting,
  highlight,
}: {
  party: CharacterPublic[]
  targeting: RoomTargeting
  highlight?: Highlight | null
}) {
  const { selected, armed, selectHero, control } = targeting
  const fight = control?.fight ?? null
  const click = (hero: CharacterPublic) => {
    if (!armed) {
      selectHero(hero.id)
      return
    }
    reportPick(targeting, { id: hero.id, side: "hero", name: hero.name })
  }
  return (
    <ul
      data-testid="room-party"
      className="absolute inset-x-0 bottom-3 flex items-end gap-4 pl-[6%]"
    >
      {party.map((hero) => {
        const isSelected = selected?.id === hero.id
        // gdy świeci się umiejętność: możliwe cele złote, reszta przygaszona
        const valid =
          armed && selected
            ? canTarget(armed, selected.id, { id: hero.id, side: "hero" })
            : null
        const active = highlight?.actor === hero.id
        const hit = highlight?.targets.includes(hero.id) ?? false
        const acted =
          !!fight &&
          !fight.result &&
          (fight.phase ?? "heroes") === "heroes" &&
          (fight.acted ?? []).includes(hero.id)
        // w walce paski z jej stanu (serwer dostaje zmiany z opóźnieniem)
        const vitals = fight?.vitals?.[hero.id] ?? hero
        return (
          <li key={hero.id}>
            <button
              type="button"
              data-testid="room-hero"
              data-hero={hero.id}
              data-selected={isSelected || undefined}
              data-target={valid === null ? undefined : String(valid)}
              data-active={active || undefined}
              data-hit={hit || undefined}
              data-acted={acted || undefined}
              data-health={vitals.health}
              onClick={() => click(hero)}
              className={`flex w-36 flex-col items-center rounded-lg p-1 transition-[opacity,box-shadow] ${
                hit
                  ? HIT_RING
                  : active
                    ? ACTIVE_RING
                    : valid === true
                      ? "cursor-crosshair shadow-[0_0_0_3px_#e0b34a,0_0_24px_rgba(224,179,74,0.6)]"
                      : valid === false
                        ? "cursor-not-allowed opacity-40"
                        : isSelected
                          ? "shadow-[0_0_0_2px_rgba(224,179,74,0.8)]"
                          : "cursor-pointer hover:shadow-[0_0_0_2px_rgba(207,200,190,0.4)]"
              } ${acted && !hit && !active ? "opacity-60 saturate-50" : ""}`}
            >
              <Silhouette hero={hero} />
              <div className="mt-1 w-full rounded-md bg-sadza/85 px-2 py-1.5 text-left">
                <p className="truncate text-center text-base text-swieca">
                  {hero.name}
                </p>
                {acted && (
                  <p className="text-center text-xs text-posciel/60">
                    ruch wykonany
                  </p>
                )}
                <div className="space-y-0.5">
                  <Bar
                    label="Zdrowie"
                    value={vitals.health}
                    color="bg-[#b8322c]"
                  />
                  <Bar
                    label="Psychika"
                    value={vitals.psyche}
                    color="bg-szept"
                  />
                  {vitals.mana !== null && (
                    <Bar
                      label="Mana"
                      value={vitals.mana}
                      color="bg-[#4f6fb8]"
                    />
                  )}
                </div>
              </div>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

function Silhouette({ hero }: { hero: CharacterPublic }) {
  const src = silhouetteImage(hero)
  const [missing, setMissing] = useState(false)
  return missing ? (
    <div
      data-testid="room-silhouette-missing"
      className="flex h-[30svh] w-24 items-center justify-center rounded-t-full border-2 border-dashed border-posciel/40 bg-sadza/40 text-center text-xs text-posciel/60"
    >
      {src.split("/").pop()}
    </div>
  ) : (
    <img
      src={src}
      alt=""
      data-testid="room-silhouette"
      draggable={false}
      className="h-[30svh] w-auto object-contain drop-shadow-[0_6px_10px_rgba(0,0,0,0.8)]"
      onError={() => setMissing(true)}
    />
  )
}

/**
 * Ramka pod pokojem: karta wybranego bohatera, jego umiejętności (do
 * kliknięcia) i dokładne statystyki.
 */
export function PartyFrame({
  party,
  targeting,
  fight,
}: {
  party: CharacterPublic[]
  targeting: RoomTargeting
  fight?: FightState | null
}) {
  const { data: classNames } = useClassNames()
  const hero = targeting.selected
  return (
    <section
      data-testid="room-frame"
      className="flex h-full min-h-0 border-t-2 border-swieca/50 bg-sadza/95 p-3"
    >
      {!hero || party.length === 0 ? (
        <p className="m-auto text-posciel/60">Brak drużyny na wyprawie</p>
      ) : (
        <HeroPanel
          key={hero.id}
          hero={hero}
          className={classNames?.get(hero.class_id)}
          targeting={targeting}
          fight={fight ?? null}
        />
      )}
    </section>
  )
}

function HeroPanel({
  hero,
  className,
  targeting,
  fight,
}: {
  hero: CharacterPublic
  className: string | undefined
  targeting: RoomTargeting
  fight: FightState | null
}) {
  const { details, stats } = useHeroDetails(hero)
  const classDefense = useClassDefense()
  const { armed, toggleSkill, control } = targeting
  const inFight = !!fight && !fight.result
  const enemiesTurn = inFight && fight?.phase === "enemies"
  const acted = inFight && (fight?.acted ?? []).includes(hero.id)
  const stunned = inFight && (fight?.heroes[hero.id]?.stunned ?? 0) > 0
  const canAct = !control || control.canAct(hero.id)
  const vitals = fight?.vitals?.[hero.id] ?? hero
  const armor =
    stats && classDefense
      ? heroArmor(
          hero.class_id,
          stats.defense,
          classDefense.get(hero.class_id) ?? stats.defense,
        )
      : null
  return (
    <article
      data-testid="room-hero-panel"
      data-hero={hero.id}
      className="flex min-h-0 w-full flex-col overflow-hidden rounded-lg border border-popiol bg-[#141318]"
    >
      <header className="flex items-baseline justify-between gap-2 border-b border-popiol/60 px-3 py-1.5">
        <p className="truncate text-lg text-swieca">{hero.name}</p>
        <p className="text-sm text-posciel/70">
          {className ?? "Bohater"}, poziom {hero.level}
        </p>
        <p data-testid="room-plan" className="ml-auto text-sm">
          {armed ? (
            <span className="text-swieca">
              {armed.name}: kliknij{" "}
              {armed.target === "enemy" || armed.target === "enemies"
                ? "wroga"
                : armed.target === "self"
                  ? "tego bohatera"
                  : "sojusznika"}
            </span>
          ) : enemiesTurn ? (
            <span className="text-[#e2675c]">Ruch wrogów…</span>
          ) : acted ? (
            <span className="text-posciel/60">Ruch wykonany w tej turze</span>
          ) : stunned ? (
            <span className="text-posciel/60">Ogłuszony: traci ruch</span>
          ) : inFight ? (
            <span className="text-posciel/50">
              Kliknij wroga (atak) albo wybierz umiejętność
            </span>
          ) : (
            <span className="text-posciel/50">Wybierz umiejętność</span>
          )}
        </p>
      </header>
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-4 px-3 py-2">
        <ul
          data-testid="room-hero-skills"
          className="grid min-h-0 grid-cols-2 content-start gap-2 overflow-y-auto"
        >
          {details ? (
            [basicAttack(hero), ...details.skills].map((skill) => {
              const cooldown = cooldownLeft(fight, hero.id, skill.id)
              const manaCost = parseEffects(skill.effects).mana_cost ?? 0
              const noMana = manaCost > 0 && (vitals.mana ?? 0) < manaCost
              return (
                <SkillRow
                  key={skill.id}
                  skill={skill}
                  armed={armed?.id === skill.id}
                  planned={false}
                  cooldown={cooldown}
                  blocked={
                    inFight && !canAct
                      ? enemiesTurn
                        ? "ruch wrogów"
                        : acted
                          ? "ruch wykonany"
                          : stunned
                            ? "ogłuszony"
                            : "trwa ruch"
                      : cooldown > 0
                        ? `odnowienie: ${cooldown} tur`
                        : noMana
                          ? "za mało many"
                          : null
                  }
                  onClick={() => toggleSkill(skill)}
                />
              )
            })
          ) : (
            <li className="text-sm text-posciel/60">…</li>
          )}
        </ul>
        <dl
          data-testid="room-hero-stats"
          className="grid min-h-0 grid-cols-2 content-start gap-x-4 overflow-y-auto border-l border-popiol/60 pl-4 text-sm"
        >
          <Stat label="Zdrowie" value={`${vitals.health}/100`} />
          <Stat label="Psychika" value={`${vitals.psyche}/100`} />
          {vitals.mana !== null && (
            <Stat label="Mana" value={`${vitals.mana}/100`} />
          )}
          <Stat label="Doświadczenie" value={number(hero.xp)} />
          {stats ? (
            <>
              <Stat label="Atak" value={number(stats.attack)} />
              <Stat label="Celność" value={`${number(stats.accuracy)}%`} />
              <Stat
                label="Pancerz"
                value={armor === null ? "…" : `−${armor}% obrażeń`}
              />
              <Stat label="Szybkość" value={number(stats.speed)} />
              <Stat
                label="Obrażenia"
                value={percent(stats.damage_dealt_mult)}
              />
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
            <p className="col-span-2 text-posciel/60">Wczytywanie…</p>
          )}
          <Stat label="Broń" value={`poziom ${hero.weapon_level}`} />
          <Stat label="Zbroja" value={`poziom ${hero.armor_level}`} />
          <Stat label="Artefakt" value={details?.artifact?.name ?? "brak"} />
        </dl>
      </div>
    </article>
  )
}

const TARGETS: Record<string, string> = {
  self: "siebie",
  ally: "sojusznik",
  allies: "sojusznicy",
  enemy: "wróg",
  enemies: "wrogowie",
}

/** Umiejętność: nazwa, opis i liczby (cel, moc, czas, odnowienie).
 * Kliknięta świeci się i czeka na wybór celu; bierna nie do kliknięcia. */
function SkillRow({
  skill,
  armed,
  planned,
  cooldown = 0,
  blocked = null,
  onClick,
}: {
  skill: SkillPublic
  armed: boolean
  planned: boolean
  cooldown?: number
  blocked?: string | null
  onClick: () => void
}) {
  const passive = isPassive(skill)
  const facts = [
    passive ? "bierna" : null,
    `cel: ${TARGETS[skill.target] ?? skill.target}`,
    skill.power > 0 ? `moc ×${number(skill.power)}` : null,
    skill.duration > 0 ? `${skill.duration} tur` : null,
    skill.cooldown > 0 ? `odnowienie ${skill.cooldown}` : null,
  ].filter(Boolean)
  return (
    <li>
      <button
        type="button"
        data-testid="room-skill"
        data-skill={skill.id}
        data-armed={armed || undefined}
        data-cooldown={cooldown || undefined}
        disabled={passive || !!blocked}
        onClick={onClick}
        className={`h-full w-full rounded-md border px-2.5 py-1.5 text-left text-sm transition-[border-color,box-shadow,background-color] ${
          armed
            ? "border-swieca bg-swieca/15 shadow-[0_0_14px_rgba(224,179,74,0.55)]"
            : planned
              ? "border-swieca/50 bg-sadza/60"
              : "border-popiol/70 bg-sadza/60 hover:border-swieca/60"
        } disabled:cursor-default disabled:opacity-60 disabled:hover:border-popiol/70`}
      >
        <p className={armed ? "text-swieca" : "text-posciel"}>{skill.name}</p>
        <p className="text-xs leading-snug text-posciel/60">
          {skill.description}
        </p>
        <p className="text-xs text-swieca/80">{facts.join(" · ")}</p>
        {blocked && <p className="text-xs text-[#e2675c]">{blocked}</p>}
      </button>
    </li>
  )
}

/** Grafika przeciwnika: enemies/<id>.png, boss: bosses/<id>.png. */
const enemyImage = (e: EnemyUnit) =>
  `/assets/${e.isBoss ? "bosses" : "enemies"}/${e.defId}.png`

/**
 * Przeciwnicy po prawej stronie pokoju (zwróceni w stronę drużyny), pod
 * każdym imię i pasek zdrowia. Gdy świeci się umiejętność na wroga,
 * kliknięcie wybiera cel.
 */
export function EnemyLine({
  enemies,
  targeting,
  highlight,
}: {
  enemies: EnemyUnit[]
  targeting: RoomTargeting
  highlight?: Highlight | null
}) {
  const { selected, armed, control } = targeting
  // bez podświetlonej umiejętności kliknięcie wroga to atak podstawowy
  const aimed = armed ?? (selected ? basicAttack(selected) : null)
  return (
    <ul
      data-testid="room-enemies"
      className="absolute right-[4%] bottom-3 flex flex-row-reverse items-end gap-3"
    >
      {enemies.map((enemy, index) => {
        const dead = enemy.health <= 0
        const canAct = !!selected && !!control?.canAct(selected.id)
        const valid =
          aimed && selected && !dead && (armed || canAct)
            ? canTarget(aimed, selected.id, { id: index, side: "enemy" })
            : null
        const active = highlight?.actor === enemy.uid
        const hit = highlight?.targets.includes(enemy.uid) ?? false
        const click = () => {
          if (dead) return
          reportPick(targeting, { id: index, side: "enemy", name: enemy.name })
        }
        return (
          <li key={enemy.uid}>
            <button
              type="button"
              data-testid="room-enemy"
              data-enemy={enemy.uid}
              data-enemy-id={enemy.defId}
              data-health={enemy.health}
              data-dead={dead || undefined}
              data-active={active || undefined}
              data-hit={hit || undefined}
              data-target={valid === null ? undefined : String(valid)}
              onClick={click}
              className={`flex flex-col items-center rounded-lg p-1 transition-[opacity,box-shadow] ${
                enemy.isBoss ? "w-56" : "w-36"
              } ${
                hit
                  ? HIT_RING
                  : active
                    ? ACTIVE_RING
                    : dead
                      ? "cursor-default opacity-35 grayscale"
                      : valid === true
                        ? "cursor-crosshair shadow-[0_0_0_3px_#c8231f,0_0_24px_rgba(200,35,31,0.6)]"
                        : valid === false
                          ? "cursor-not-allowed opacity-50"
                          : "cursor-default"
              }`}
            >
              <EnemyFigure enemy={enemy} />
              <div className="mt-1 w-full rounded-md bg-sadza/85 px-2 py-1.5 text-left">
                <p className="truncate text-center text-base text-[#e2675c]">
                  {enemy.name}
                </p>
                <div className="flex justify-between text-sm">
                  <span className="text-posciel/70">Zdrowie</span>
                  <span>
                    {enemy.health}/{enemy.maxHealth}
                  </span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-popiol/70">
                  <div
                    className="h-full rounded-full bg-[#b8322c]"
                    style={{
                      width: `${(100 * enemy.health) / enemy.maxHealth}%`,
                    }}
                  />
                </div>
                <EnemyStatus enemy={enemy} />
              </div>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

function EnemyStatus({ enemy }: { enemy: EnemyUnit }) {
  const s = enemy.status
  const tags = [
    s.stunned > 0 ? "ogłuszony" : null,
    s.dots.length ? "płonie / zatruty" : null,
    s.defenseBonus.some((t) => t.value > 0) ? "pancerz +" : null,
    s.defenseBonus.some((t) => t.value < 0) ? "pancerz −" : null,
    s.damageMult.length ? "wzmocniony" : null,
  ].filter(Boolean)
  if (!tags.length) return null
  return (
    <p className="mt-0.5 text-center text-xs text-swieca/80">
      {tags.join(" · ")}
    </p>
  )
}

function EnemyFigure({ enemy }: { enemy: EnemyUnit }) {
  const src = enemyImage(enemy)
  const [missing, setMissing] = useState(false)
  return missing ? (
    <div className="flex h-[26svh] w-24 items-center justify-center rounded-t-full border-2 border-dashed border-[#e2675c]/40 bg-sadza/40 text-center text-xs text-posciel/60">
      {src.split("/").slice(-2).join("/")}
    </div>
  ) : (
    <img
      src={src}
      alt=""
      data-testid="room-enemy-image"
      draggable={false}
      className={`${enemy.isBoss ? "h-[34svh]" : "h-[26svh]"} w-auto object-contain drop-shadow-[0_6px_10px_rgba(0,0,0,0.8)]`}
      onError={() => setMissing(true)}
    />
  )
}
