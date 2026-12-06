import { createFileRoute } from "@tanstack/react-router"
import { useEffect } from "react"

import { leaveForge } from "@/components/Forge/Forge"

export const Route = createFileRoute("/_layout/blacksmith")({
  component: Blacksmith,
  head: () => ({
    meta: [
      {
        title: "Kowal",
      },
    ],
  }),
})

// Podstrona: Kowal. Pole na bohatera i ramki ulepszeń leżą na grafice
// (ForgeCell w SideArt, położenie FORGE_PLACES w src/lib/art.ts).
function Blacksmith() {
  // po wyjściu z kuźni bohater z kowadła wraca na pasek
  useEffect(() => leaveForge, [])
  return null
}
