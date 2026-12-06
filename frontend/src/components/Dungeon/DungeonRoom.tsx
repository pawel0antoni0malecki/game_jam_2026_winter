import { DoorOpen } from "lucide-react"
import { useEffect, useState } from "react"
import { createPortal } from "react-dom"

import type { DungeonNode, DungeonState } from "@/lib/dungeon"
import { roomImage, roomOf } from "@/lib/dungeon"
import {
  EnemyLine,
  PartyFrame,
  RoomStage,
  useRoomParty,
  useRoomTargeting,
} from "./RoomParty"
import { useRoomFight } from "./useRoomFight"

const NAMES: Record<DungeonNode["difficulty"], string> = {
  start: "Wejście",
  easy: "Łatwy",
  medium: "Średni",
  hard: "Trudny",
}

/**
 * Pokój walki węzła lochu: grafika wylosowanego pokoju (1-8) na całym
 * ekranie, drużyna po lewej, przeciwnicy po prawej. Gracz planuje akcje
 * bohaterów (umiejętność i cel) i klika „Koniec tury”: przeciwnicy
 * odpowiadają sami (lib/combat). Bez wrogów: „Wróć do mapy”; drużyna
 * poległa: powrót do miasta.
 */
export function DungeonRoom({
  state,
  node,
  level,
  update,
  onLeave,
  onDefeat,
  leaving,
}: {
  state: DungeonState
  node: DungeonNode
  level: number
  update: (fn: (now: DungeonState) => DungeonState) => void
  onLeave: () => void
  onDefeat: () => void
  leaving: boolean
}) {
  const room = roomOf(node) ?? 1
  const src = roomImage(room)
  const [missing, setMissing] = useState(false)

  const party = useRoomParty()
  const { fight, act, canAct, highlight, ready } = useRoomFight({
    state,
    node,
    level,
    party,
    update,
  })
  const targeting = useRoomTargeting(party, { act, canAct, fight })
  const cleared = fight?.result === "won"
  const lost = fight?.result === "lost"
  const fighting = !!fight && !fight.result && !lost

  // Escape: zgaszenie podświetlonej umiejętności
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") targeting.cancel()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  })

  // na całym ekranie (nad mapą, nagłówkiem i licznikiem złota): u góry
  // pokój z drużyną i wrogami, pod spodem ramka z umiejętnościami
  return createPortal(
    <div
      data-testid="dungeon-room"
      data-room={room}
      data-node={node.id}
      data-fight={
        !fight ? "loading" : (fight.result ?? (ready ? "active" : "loading"))
      }
      className="fixed inset-0 z-40 flex flex-col overflow-hidden bg-pustka font-gothic text-posciel"
    >
      <div data-testid="room-stage" className="relative min-h-0 flex-1">
        {missing ? (
          // podpowiedź na dole: środek zajmuje okno powrotu na mapę
          <div className="flex h-full items-start justify-center border-2 border-dashed border-muted-foreground/30 pt-20">
            <p
              data-testid="room-missing"
              className="text-center text-sm text-muted-foreground"
            >
              Miejsce na grafikę pokoju {room}
              <br />
              <code>frontend/public{src}</code>
            </p>
          </div>
        ) : (
          <img
            key={src}
            src={src}
            alt=""
            data-testid="room-image"
            draggable={false}
            className="h-full w-full object-cover"
            onError={() => setMissing(true)}
          />
        )}

        <p className="absolute top-4 left-5 rounded-md bg-sadza/80 px-4 py-1.5 text-2xl text-swieca">
          Pokój {room} · {NAMES[node.difficulty]}
          {fight && !cleared && (
            <span
              data-testid="room-round"
              className="ml-3 text-lg text-posciel/80"
            >
              Tura {fight.round}
            </span>
          )}
        </p>

        <RoomStage party={party} targeting={targeting} highlight={highlight} />
        {fight && (
          <EnemyLine
            enemies={fight.enemies}
            targeting={targeting}
            highlight={highlight}
          />
        )}

        {fight && fight.log.length > 0 && (
          <ol
            data-testid="room-log"
            data-count={fight.log.length}
            className="absolute top-4 right-5 flex max-h-[40%] w-[26rem] flex-col justify-end overflow-hidden rounded-md bg-sadza/80 px-3 py-2 text-sm"
          >
            {fight.log.slice(-8).map((line, i) => (
              <li
                // biome-ignore lint/suspicious/noArrayIndexKey: dziennik tylko dopisywany
                key={`${fight.log.length}-${i}`}
                className="leading-snug text-posciel/85"
              >
                {line}
              </li>
            ))}
          </ol>
        )}

        {fighting && (
          <p
            data-testid="room-phase"
            data-phase={fight?.phase ?? "heroes"}
            className={`absolute top-20 left-5 rounded-md bg-sadza/85 px-4 py-1.5 text-lg ${
              fight?.phase === "enemies" ? "text-[#e2675c]" : "text-swieca"
            }`}
          >
            {fight?.phase === "enemies"
              ? "Ruch wrogów"
              : "Twój ruch: wybierz bohatera i kliknij cel"}
          </p>
        )}

        {cleared && (
          // nie ma już wrogów: powrót na mapę (u góry, nad drużyną)
          <div
            data-testid="room-cleared"
            className="absolute top-6 left-1/2 flex w-fit -translate-x-1/2 flex-col items-center gap-3 rounded-lg border border-swieca/60 bg-sadza/95 px-8 py-5 text-center shadow-2xl"
          >
            <p className="text-xl text-swieca">W pokoju nie ma już wrogów</p>
            <button
              type="button"
              data-testid="room-return"
              onClick={onLeave}
              disabled={leaving}
              className="flex items-center gap-2 rounded-sm border border-popiol bg-ostrzezenie px-5 py-1 text-lg transition-colors hover:bg-swieca disabled:opacity-60"
            >
              <DoorOpen className="size-5" aria-hidden />
              Wróć do mapy
            </button>
          </div>
        )}

        {lost && (
          <div
            data-testid="room-lost"
            className="absolute top-1/3 left-1/2 flex w-fit -translate-x-1/2 flex-col items-center gap-3 rounded-lg border border-[#c8231f]/70 bg-sadza/95 px-8 py-5 text-center shadow-2xl"
          >
            <p className="text-xl text-[#e2675c]">Drużyna poległa</p>
            <button
              type="button"
              data-testid="room-defeat-return"
              onClick={onDefeat}
              disabled={leaving}
              className="rounded-sm border border-popiol bg-sadza px-5 py-1 text-lg transition-colors hover:bg-popiol disabled:opacity-60"
            >
              Wróć do miasta
            </button>
          </div>
        )}
      </div>

      <div className="h-[34svh] shrink-0">
        <PartyFrame party={party} targeting={targeting} fight={fight} />
      </div>
    </div>,
    document.body,
  )
}
