import { createFileRoute } from "@tanstack/react-router"

import { Recruits } from "@/components/Tavern/Recruits"

export const Route = createFileRoute("/_layout/tavern")({
  component: Tavern,
  head: () => ({
    meta: [
      {
        title: "Karczma",
      },
    ],
  }),
})

// Podstrona: Karczma. Grafika w tle (SideArt w _layout.tsx), z prawej
// przewijana lista kart z postaciami do zwerbowania.
function Tavern() {
  return <Recruits />
}
