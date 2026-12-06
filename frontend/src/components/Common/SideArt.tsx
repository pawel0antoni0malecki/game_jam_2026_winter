import { useRouterState } from "@tanstack/react-router"
import { type ComponentType, useState } from "react"
import { ArenaSlot, FightButton } from "@/components/Arena/Arena"
import { ExpeditionControls } from "@/components/Arena/Expedition"
import { CityBuilding } from "@/components/City/CityBuilding"
import { ForgeCell } from "@/components/Forge/Forge"
import {
  type HotspotCellProps,
  InventoryCell,
} from "@/components/Inventory/InventoryCell"
import { AsylumCell, BedCell } from "@/components/Wards/WardCell"

import { PAGE_HOTSPOTS, pageArt } from "@/lib/art"

// Grafika wypełniająca całą prawą część ekranu po zalogowaniu (wszystko
// na prawo od paska z Dashboard / Items). Każda podstrona może mieć własną
// grafikę (lista w src/lib/art.ts). Obraz jest rozciągany na cały obszar
// (object-fill): widać go w całości, bez przycinania, kosztem proporcji.
// Dopóki pliku nie ma, widać podpowiedź, gdzie go wrzucić.
export function SideArt() {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const src = pageArt(pathname)
  // key: po zmianie podstrony stan "brak pliku" liczy się od nowa
  return <ArtImage key={src} src={src} />
}

function ArtImage({ src }: { src: string }) {
  const [missing, setMissing] = useState(false)

  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 z-0">
      {missing ? (
        <div className="flex h-full items-center justify-center border-2 border-dashed border-muted-foreground/30">
          <p className="text-center text-sm text-muted-foreground">
            Miejsce na grafikę
            <br />
            <code>frontend/public{src}</code>
          </p>
        </div>
      ) : (
        <img
          src={src}
          alt=""
          className="h-full w-full object-fill"
          onError={() => setMissing(true)}
        />
      )}
    </div>
  )
}

/**
 * Podświetlenie miejsc na grafice po najechaniu myszką (np. przegródek
 * ekwipunku). Leży nad treścią strony, ale łapie mysz tylko na samych
 * przegródkach. Współrzędne w procentach pasują do grafiki, bo grafika
 * też jest rozciągnięta na cały obszar.
 */
/** Przegródka bez treści (domyślna dla podstron bez własnej). */
function PlainCell({ index, className, style }: HotspotCellProps) {
  return (
    <div data-testid={`hotspot-${index}`} className={className} style={style} />
  )
}

/** Treść przegródek dla podstron, które coś w nich pokazują. */
const PAGE_CELLS: Record<string, ComponentType<HotspotCellProps>> = {
  "/items": InventoryCell,
  "/infirmary": BedCell,
  "/psychiatric": AsylumCell,
  "/arena": ArenaSlot,
  "/expedition": ArenaSlot,
  "/blacksmith": ForgeCell,
  "/": CityBuilding,
}

/** Dodatkowe elementy na grafice podstrony (np. napis „Walcz” na arenie). */
const PAGE_OVERLAYS: Record<string, ComponentType> = {
  "/arena": FightButton,
  "/expedition": ExpeditionControls,
}

export function ArtHotspots() {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const hotspots = PAGE_HOTSPOTS[pathname]
  if (!hotspots) return null
  const Cell = PAGE_CELLS[pathname] ?? PlainCell
  const Overlay = PAGE_OVERLAYS[pathname]

  return (
    // data-shelf: obszar grafiki; upuszczenie artefaktu poza nim go usuwa
    <div data-shelf className="pointer-events-none absolute inset-0 z-20">
      {hotspots.map(([left, top, right, bottom], index) => (
        <Cell
          key={index}
          index={index}
          rect={[left, top, right, bottom]}
          // ramka z zaokrąglonymi rogami, przezroczysta w 90% (krycie 10%)
          className="pointer-events-auto absolute rounded-xl transition-colors duration-150 hover:bg-posciel/10"
          style={{
            left: `${left}%`,
            top: `${top}%`,
            width: `${right - left}%`,
            height: `${bottom - top}%`,
          }}
        />
      ))}
      {Overlay && <Overlay />}
    </div>
  )
}
