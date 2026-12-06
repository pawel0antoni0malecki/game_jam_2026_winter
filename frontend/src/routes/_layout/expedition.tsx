import { createFileRoute } from "@tanstack/react-router"

export const Route = createFileRoute("/_layout/expedition")({
  component: Expedition,
  head: () => ({
    meta: [
      {
        title: "Ekspedycja",
      },
    ],
  }),
})

// Podstrona: Ekspedycja. Na razie pusta, po prawej widać jej grafikę
// (SideArt w _layout.tsx, ścieżka w src/lib/art.ts).
function Expedition() {
  return null
}
