import { createFileRoute } from "@tanstack/react-router"

export const Route = createFileRoute("/_layout/items")({
  component: Items,
  head: () => ({
    meta: [
      {
        title: "Ekwipunek",
      },
    ],
  }),
})

// Podstrona ekwipunku: na razie pusta, po prawej widać grafikę ekwipunku
// (SideArt w _layout.tsx, ścieżka w src/lib/art.ts).
function Items() {
  return null
}
