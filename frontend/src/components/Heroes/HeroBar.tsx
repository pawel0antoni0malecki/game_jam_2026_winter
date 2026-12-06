import { useQuery } from "@tanstack/react-query"
import {
  Axe,
  Cross,
  Crosshair,
  HeartPulse,
  type LucideIcon,
  Shield,
  Sparkles,
  User,
} from "lucide-react"
import { useState } from "react"
import { createPortal } from "react-dom"

import { type CharacterPublic, GameService } from "@/client"
import { type HeroSource, useHeroDrag } from "@/components/Arena/useHeroDrag"
import { useForgeHero } from "@/components/Forge/forgeStore"
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { useImageAvailable } from "@/hooks/useImageAvailable"
import { usePlayer } from "@/hooks/usePlayer"
import { HeroStats } from "./HeroStats"

// Awatary bohaterów: każda klasa ma swój folder z 16 awatarami,
// frontend/public/assets/heroes/<folder klasy>/1.png ... 16.png
// (najlepiej kwadratowe). Dopóki pliku nie ma, widać ikonkę klasy.
const CLASS_FOLDERS: Record<number, string> = {
  1: "tank",
  2: "uzdrowiciel",
  3: "lowca",
  4: "mag",
  5: "berserk",
  6: "kleryk",
}
/**
 * Awatar bohatera, np. "tank/5". Numer (1-16) przydziela backend przy
 * tworzeniu bohatera: żaden inny bohater gracza tej samej klasy go nie ma.
 */
export function heroAvatar(hero: { class_id: number; avatar: number }) {
  const folder = CLASS_FOLDERS[hero.class_id] ?? `klasa-${hero.class_id}`
  return `${folder}/${hero.avatar}`
}

const avatarImage = (avatar: string) => `/assets/heroes/${avatar}.png`

/**
 * Sylwetka bohatera (cała postać), np. w pokoju walki: jedna na klasę,
 * frontend/public/assets/silhouettes/<folder klasy>.png (np. mag.png).
 */
export const silhouetteImage = (hero: { class_id: number }) =>
  `/assets/silhouettes/${CLASS_FOLDERS[hero.class_id] ?? `klasa-${hero.class_id}`}.png`

// zastępcze ikonki klas
const CLASS_ICONS: Record<number, LucideIcon> = {
  1: Shield,
  2: HeartPulse,
  3: Crosshair,
  4: Sparkles,
  5: Axe,
  6: Cross,
}

// limit bohaterów w drużynie (config.MAX_OWNED_CHARACTERS w backendzie)
export const MAX_HEROES = 16

/** Bohaterowie gracza: lista aktywna (drużyna), w kolejności z gry. */
export function useHeroes() {
  const player = usePlayer()
  return useQuery({
    queryKey: ["game", "lists", "active", player.data?.id],
    queryFn: async () =>
      (await GameService.readList({ path: { list_type: "active" } })).data,
    enabled: player.isSuccess,
  })
}

export function useClassNames() {
  return useQuery({
    queryKey: ["game", "catalog", "classes"],
    queryFn: async () => (await GameService.readClasses()).data,
    staleTime: Number.POSITIVE_INFINITY,
    select: (classes) => new Map(classes.map((c) => [c.id, c.name])),
  })
}

/**
 * Pasek na dole każdego ekranu po zalogowaniu: kwadraty z ikonami bohaterów
 * gracza (wyśrodkowane, przewijane w poziomie, gdy się nie mieszczą) i nad
 * nimi licznik bohaterów x/16.
 */
export function HeroBar() {
  const { data: all = [] } = useHeroes()
  const { data: classNames } = useClassNames()
  // bohater na kowadle w kuźni: na ten czas nie na pasku (licznik bez zmian)
  const forge = useForgeHero()
  const heroes = all.filter((h) => h.id !== forge)

  return (
    <footer
      data-testid="hero-bar"
      className="relative z-30 shrink-0 border-t border-popiol/70 bg-pustka/95 px-4 pt-2 pb-3 font-gothic"
    >
      <p
        data-testid="hero-count"
        className="mb-2 text-center text-base tracking-wide text-posciel"
      >
        Bohaterowie:{" "}
        <span className="text-swieca">
          {all.length}/{MAX_HEROES}
        </span>
      </p>
      {all.length === 0 ? (
        <p className="flex h-16 items-center justify-center text-sm text-posciel/60">
          Nie masz jeszcze bohaterów
        </p>
      ) : (
        <div
          data-testid="hero-scroll"
          className="overflow-x-auto [scrollbar-color:var(--color-popiol)_transparent]"
        >
          {/* w-max + mx-auto: wyśrodkowane, a gdy szersze niż pasek, przewijane */}
          <ul className="mx-auto flex w-max gap-2 pb-1">
            {heroes.map((hero) => (
              <li key={hero.id}>
                <HeroSquare
                  hero={hero}
                  className={classNames?.get(hero.class_id)}
                />
              </li>
            ))}
          </ul>
        </div>
      )}
    </footer>
  )
}

/**
 * Kwadrat bohatera (na pasku albo na polu areny): awatar, poziom, dymek
 * z imieniem i statystykami; można go przeciągnąć (useHeroDrag).
 */
export function HeroSquare({
  hero,
  className,
  from = { list: "active" },
}: {
  hero: CharacterPublic
  className: string | undefined
  from?: HeroSource
}) {
  const { ghost, handlers } = useHeroDrag(hero, from)
  // dymek zawsze sterowany stąd: podczas przeciągania zamknięty
  const [hover, setHover] = useState(false)
  return (
    <>
      <Tooltip open={hover && !ghost} onOpenChange={setHover}>
        <TooltipTrigger asChild>
          <div
            data-testid="hero"
            data-hero={hero.id}
            // artefakt upuszczony na bohatera: zakładany (InventoryCell)
            data-artifact-target={hero.id}
            data-avatar={heroAvatar(hero)}
            className={`relative size-16 cursor-grab touch-none select-none overflow-hidden rounded-lg border-2 border-popiol bg-sadza/80 transition-colors hover:border-swieca active:cursor-grabbing ${
              ghost ? "opacity-30" : ""
            }`}
            {...handlers}
          >
            <HeroIcon hero={hero} />
            <span className="absolute right-1 bottom-0 text-sm text-swieca [text-shadow:0_1px_2px_rgba(11,11,13,1)]">
              {hero.level}
            </span>
          </div>
        </TooltipTrigger>
        <TooltipContent
          side="top"
          className="pointer-events-none rounded-lg border border-popiol bg-sadza/95 px-4 py-3 font-gothic text-posciel [&_svg]:!bg-sadza [&_svg]:!fill-sadza"
        >
          <HeroStats hero={hero} className={className} />
        </TooltipContent>
      </Tooltip>
      {/* bohater pod kursorem podczas przeciągania */}
      {ghost &&
        createPortal(
          <div
            data-testid="hero-ghost"
            className="pointer-events-none fixed z-50 size-16 -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-lg border-2 border-swieca bg-sadza/90"
            style={{ left: ghost.x, top: ghost.y }}
          >
            <HeroIcon hero={hero} />
          </div>,
          document.body,
        )}
    </>
  )
}

export function HeroIcon({ hero }: { hero: CharacterPublic }) {
  const src = avatarImage(heroAvatar(hero))
  const available = useImageAvailable(src)
  if (available) {
    return (
      <img
        src={src}
        alt=""
        // bez wbudowanego przeciągania obrazka przez przeglądarkę: przerywa
        // ono przeciąganie bohatera (pointercancel)
        draggable={false}
        className="pointer-events-none h-full w-full object-cover"
      />
    )
  }
  const Icon = CLASS_ICONS[hero.class_id] ?? User
  return (
    <Icon
      aria-hidden
      className="absolute inset-0 m-auto size-8 text-posciel/80"
    />
  )
}
