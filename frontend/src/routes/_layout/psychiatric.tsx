import { createFileRoute } from "@tanstack/react-router"

export const Route = createFileRoute("/_layout/psychiatric")({
  component: Psychiatric,
  head: () => ({
    meta: [
      {
        title: "Psychiatryk",
      },
    ],
  }),
})

// Podstrona: Psychiatryk. Na razie pusta, po prawej widać jej grafikę
// (SideArt w _layout.tsx, ścieżka w src/lib/art.ts).
function Psychiatric() {
  return null
}
