import { Link } from "@tanstack/react-router"

import type { HotspotCellProps } from "@/components/Inventory/InventoryCell"
import { CITY_BUILDINGS } from "@/lib/art"

/**
 * Budynek na grafice miasta (Dashboard): podświetla się po najechaniu,
 * pokazuje nazwę i po kliknięciu przenosi na ekran budynku.
 */
export function CityBuilding({ index, className, style }: HotspotCellProps) {
  const building = CITY_BUILDINGS[index]
  return (
    <Link
      to={building.to}
      data-testid={`city-${building.to.slice(1)}`}
      aria-label={building.name}
      className={`${className} group flex cursor-pointer items-end justify-center font-gothic`}
      style={style}
    >
      <span className="mb-3 rounded-md border border-swieca/60 bg-sadza/85 px-4 py-1 text-xl tracking-wide text-swieca opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100">
        {building.name}
      </span>
    </Link>
  )
}
