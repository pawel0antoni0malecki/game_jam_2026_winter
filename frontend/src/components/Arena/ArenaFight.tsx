import { useEffect, useState } from "react"
import { createPortal } from "react-dom"

import type { ArenaSkillPublic, ArenaUnitPublic } from "@/client"
import { silhouetteImage } from "@/components/Heroes/HeroBar"
import { Bar } from "@/components/Heroes/HeroStats"
import {
  canTargetUnit,
  canUnitAct,
  clockText,
  describeEntry,
  isPassiveSkill,
  manaCost,
  needsTarget,
  resultOf,
  skillCooldown,
} from "@/lib/arena"
import { ARENA_ART } from "@/lib/art"
import { type ArenaHighlight, useArenaMatch } from "./useArenaMatch"

const ACTIVE_RING = "shadow-[0_0_0_4px_#e0b34a,0_0_30px_rgba(224,179,74,0.75)]"
const HIT_RING = "shadow-[0_0_0_4px_#d02a22,0_0_30px_rgba(208,42,34,0.75)]"

/**
 * Walka na arenie na całym ekranie: twoja drużyna po lewej, przeciwnika po
 * prawej. Ruch: wybierz bohatera (złota ramka), potem kliknij wroga (atak)
 * albo umiejętność i cel. U góry zegar 30 s, gdy to twoja tura.
 */
export function ArenaFight({
  matchId,
  onClose,
}: {
  matchId: number
  onClose: () => void
}) {
  const { match, highlight, deadline, act, sending } = useArenaMatch(matchId)
  const [selectedUid, setSelectedUid] = useState<string | null>(null)
  const [armed, setArmed] = useState<ArenaSkillPublic | null>(null)
  const [now, setNow] = useState(Date.now())

  // zegar: odświeżanie co 0,1 s
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 100)
    return () => clearInterval(id)
  }, [])

  if (!match) {
    return createPortal(
      <div
        data-testid="arena-fight"
        data-state="loading"
        className="fixed inset-0 z-40 flex items-center justify-center bg-pustka font-gothic text-2xl text-posciel"
      >
        Wczytywanie walki…
      </div>,
      document.body,
    )
  }

  const you = match.you.player_id
  const active = match.status === "active"
  const myTurn = active && match.turn === you
  const mine = match.units.filter((u) => u.owner === you)
  const theirs = match.units.filter((u) => u.owner !== you)
  const ready = mine.filter(canUnitAct)
  const selected =
    ready.find((u) => u.uid === selectedUid) ?? (myTurn ? ready[0] : null)
  const canMove = myTurn && !sending && !highlight && !!selected

  const send = async (skill: ArenaSkillPublic, target: string | null) => {
    if (!selected) return
    const ok = await act(selected.uid, skill.id, target)
    if (ok) {
      setArmed(null)
      setSelectedUid(null) // następny bohater, który może działać
    }
  }

  const clickUnit = (u: ArenaUnitPublic) => {
    if (u.owner === you && !armed) {
      if (canUnitAct(u)) setSelectedUid(u.uid)
      return
    }
    if (!canMove || !selected) return
    const skill = armed ?? selected.skills[0] // bez umiejętności: atak
    if (!canTargetUnit(skill, selected, u, match.units)) return
    void send(skill, u.uid)
  }

  const clickSkill = (skill: ArenaSkillPublic) => {
    if (!canMove || !selected) return
    if (!needsTarget(skill)) {
      void send(skill, null) // wszyscy wrogowie / sojusznicy / siebie
      return
    }
    setArmed((a) => (a?.id === skill.id ? null : skill))
  }

  const msLeft = Math.max(0, deadline - now)
  const result = active ? null : resultOf(match)

  return createPortal(
    <div
      data-testid="arena-fight"
      data-state={match.status}
      data-turn={myTurn ? "you" : "opponent"}
      data-version={match.version}
      className="fixed inset-0 z-40 flex flex-col overflow-hidden bg-pustka font-gothic text-posciel"
    >
      <div className="relative min-h-0 flex-1">
        <img
          src={ARENA_ART}
          alt=""
          draggable={false}
          className="absolute inset-0 h-full w-full object-cover opacity-60"
        />

        <p className="absolute top-4 left-5 rounded-md bg-sadza/85 px-4 py-1.5 text-xl">
          <span data-testid="arena-you" className="text-swieca">
            {match.you.nick}
          </span>
          <span className="mx-2 text-posciel/60">kontra</span>
          <span data-testid="arena-opponent" className="text-[#e2675c]">
            {match.opponent.nick}
          </span>
          <span
            data-testid="arena-round"
            className="ml-3 text-base text-posciel/70"
          >
            Tura {match.round}
          </span>
        </p>

        {active && (
          // zegar u góry ekranu: odlicza, gdy to twoja tura
          <div className="absolute top-3 left-1/2 flex -translate-x-1/2 flex-col items-center">
            {myTurn ? (
              <div
                data-testid="arena-clock"
                data-seconds={clockText(msLeft)}
                className={`flex size-20 items-center justify-center rounded-full border-4 bg-sadza/90 text-4xl tabular-nums ${
                  msLeft <= 10_000
                    ? "border-[#c8231f] text-[#ef3b33]"
                    : "border-swieca text-swieca"
                }`}
              >
                {clockText(msLeft)}
              </div>
            ) : null}
            <p
              data-testid="arena-turn"
              className={`mt-1 rounded-md bg-sadza/85 px-3 py-1 text-lg ${
                myTurn ? "text-swieca" : "text-[#e2675c]"
              }`}
            >
              {myTurn ? "Twój ruch" : "Ruch przeciwnika…"}
            </p>
          </div>
        )}

        {match.log.length > 0 && (
          <ol
            data-testid="arena-log"
            className="absolute top-4 right-5 flex max-h-[40%] w-[26rem] flex-col justify-end overflow-hidden rounded-md bg-sadza/85 px-3 py-2 text-sm"
          >
            {match.log.slice(-8).map((e) => (
              <li
                key={e.seq}
                data-seq={e.seq}
                className="leading-snug text-posciel/85"
              >
                {describeEntry(e, match.units, you)}
              </li>
            ))}
          </ol>
        )}

        <Side
          testId="arena-mine"
          units={mine}
          side="left"
          selected={selected?.uid ?? null}
          highlight={highlight}
          onClick={clickUnit}
          targetable={(u) =>
            armed && selected && canMove
              ? canTargetUnit(armed, selected, u, match.units)
              : null
          }
        />
        <Side
          testId="arena-theirs"
          units={theirs}
          side="right"
          selected={null}
          highlight={highlight}
          onClick={clickUnit}
          targetable={(u) =>
            selected && canMove
              ? canTargetUnit(
                  armed ?? selected.skills[0],
                  selected,
                  u,
                  match.units,
                )
              : null
          }
        />

        {result && (
          <div
            data-testid="arena-result"
            data-won={result.won}
            className="absolute top-1/4 left-1/2 flex w-fit -translate-x-1/2 flex-col items-center gap-3 rounded-xl border-4 border-white bg-sadza/95 px-10 py-6 text-center shadow-2xl"
          >
            <p
              className={`text-4xl ${result.won ? "text-swieca" : "text-[#e2675c]"}`}
            >
              {result.won ? "Zwycięstwo!" : "Porażka"}
            </p>
            <p className="text-lg">{result.reason}</p>
            <p
              data-testid="arena-gold"
              data-gold={result.gold}
              className="text-2xl text-swieca"
            >
              +{result.gold.toLocaleString("pl-PL")} złota
            </p>
            <p className="text-sm text-posciel/70">
              Bohaterowie wracają do drużyny w pełni zdrowi.
            </p>
            <button
              type="button"
              data-testid="arena-close"
              onClick={onClose}
              className="rounded-sm border border-white bg-ostrzezenie px-6 py-1 text-lg transition-colors hover:bg-swieca"
            >
              Wróć na arenę
            </button>
          </div>
        )}
      </div>

      <section
        data-testid="arena-frame"
        className="flex h-[26svh] shrink-0 gap-4 border-t-2 border-swieca/50 bg-sadza/95 p-3"
      >
        {selected && active ? (
          <>
            <div className="w-48 shrink-0">
              <p data-testid="arena-selected" className="text-2xl text-swieca">
                {selected.name}
              </p>
              <p className="text-sm text-posciel/70">
                {selected.class_name} · poziom {selected.level}
              </p>
              <p className="text-sm text-posciel/70">
                Pancerz −{selected.armor}% obrażeń
              </p>
              <p className="mt-2 text-sm text-posciel/80">
                {!myTurn
                  ? "Czekaj na ruch przeciwnika"
                  : armed
                    ? `${armed.name}: kliknij cel`
                    : "Kliknij wroga (atak) albo wybierz umiejętność"}
              </p>
            </div>
            <ul className="grid min-w-0 flex-1 grid-cols-2 gap-2 overflow-y-auto xl:grid-cols-3">
              {selected.skills.map((s) => {
                const cd = skillCooldown(selected, s)
                const cost = manaCost(s)
                const blocked =
                  !canMove ||
                  isPassiveSkill(s) ||
                  cd > 0 ||
                  (cost > 0 && (selected.mana ?? 0) < cost)
                return (
                  <li key={s.id}>
                    <button
                      type="button"
                      data-testid="arena-skill"
                      data-skill={s.id}
                      data-armed={armed?.id === s.id || undefined}
                      disabled={blocked}
                      onClick={() => clickSkill(s)}
                      className={`h-full w-full rounded-md border px-3 py-1.5 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                        armed?.id === s.id
                          ? "border-swieca bg-swieca/20"
                          : "border-posciel/30 bg-[#141318] hover:border-swieca/70"
                      }`}
                    >
                      <p className="text-base text-swieca">
                        {s.name}
                        {cd > 0 && (
                          <span className="ml-2 text-xs text-posciel/60">
                            odnawia się: {cd}
                          </span>
                        )}
                        {cost > 0 && (
                          <span className="ml-2 text-xs text-[#7f9be0]">
                            mana {cost}
                          </span>
                        )}
                      </p>
                      <p className="line-clamp-2 text-xs text-posciel/70">
                        {s.description}
                      </p>
                    </button>
                  </li>
                )
              })}
            </ul>
          </>
        ) : (
          <p className="m-auto text-lg text-posciel/70">
            {!active
              ? "Walka zakończona"
              : myTurn
                ? "Brak bohaterów do ruchu"
                : "Ruch przeciwnika…"}
          </p>
        )}
      </section>
    </div>,
    document.body,
  )
}

function Side({
  testId,
  units,
  side,
  selected,
  highlight,
  onClick,
  targetable,
}: {
  testId: string
  units: ArenaUnitPublic[]
  side: "left" | "right"
  selected: string | null
  highlight: ArenaHighlight | null
  onClick: (u: ArenaUnitPublic) => void
  targetable: (u: ArenaUnitPublic) => boolean | null
}) {
  return (
    <ul
      data-testid={testId}
      className={`absolute bottom-3 flex items-end gap-3 ${
        side === "left" ? "left-[3%]" : "right-[3%] flex-row-reverse"
      }`}
    >
      {units.map((u) => {
        const down = u.health <= 0
        const active = highlight?.actor === u.uid
        const hit = highlight?.targets.includes(u.uid) ?? false
        const valid = down ? null : targetable(u)
        return (
          <li key={u.uid}>
            <button
              type="button"
              data-testid="arena-unit"
              data-uid={u.uid}
              data-health={u.health}
              data-acted={u.acted || undefined}
              data-down={down || undefined}
              data-selected={selected === u.uid || undefined}
              data-active={active || undefined}
              data-hit={hit || undefined}
              data-target={valid === null ? undefined : String(valid)}
              onClick={() => onClick(u)}
              className={`flex w-32 flex-col items-center rounded-lg p-1 transition-[opacity,box-shadow] ${
                hit
                  ? HIT_RING
                  : active
                    ? ACTIVE_RING
                    : selected === u.uid
                      ? "shadow-[0_0_0_3px_rgba(224,179,74,0.9)]"
                      : valid === true
                        ? "cursor-crosshair shadow-[0_0_0_2px_#e0b34a]"
                        : ""
              } ${down ? "opacity-35 grayscale" : u.acted && !hit && !active ? "opacity-70" : ""}`}
            >
              <img
                src={silhouetteImage(u)}
                alt=""
                draggable={false}
                className={`h-[26svh] w-auto object-contain drop-shadow-[0_6px_10px_rgba(0,0,0,0.8)] ${
                  side === "right" ? "-scale-x-100" : ""
                } ${down ? "rotate-12" : ""}`}
                onError={(e) => {
                  e.currentTarget.style.visibility = "hidden"
                }}
              />
              <div className="mt-1 w-full rounded-md bg-sadza/85 px-2 py-1 text-left">
                <p className="truncate text-center text-sm text-swieca">
                  {u.name}
                </p>
                <p className="text-center text-xs text-posciel/60">
                  {down
                    ? "pokonany"
                    : u.stunned > 0
                      ? "ogłuszony"
                      : u.acted
                        ? "ruch wykonany"
                        : `pancerz ${u.armor}%`}
                </p>
                <Bar label="Zdrowie" value={u.health} color="bg-[#b8322c]" />
                {u.mana !== null && (
                  <Bar label="Mana" value={u.mana} color="bg-[#4f6fb8]" />
                )}
              </div>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
