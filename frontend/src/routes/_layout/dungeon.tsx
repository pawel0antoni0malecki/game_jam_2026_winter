import { createFileRoute } from "@tanstack/react-router"

import { DungeonMap } from "@/components/Dungeon/DungeonMap"

export const Route = createFileRoute("/_layout/dungeon")({
  component: DungeonMap,
  head: () => ({
    meta: [
      {
        title: "Loch",
      },
    ],
  }),
})
