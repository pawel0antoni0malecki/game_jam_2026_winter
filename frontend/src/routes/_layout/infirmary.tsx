import { createFileRoute } from "@tanstack/react-router"

export const Route = createFileRoute("/_layout/infirmary")({
  component: Infirmary,
  head: () => ({
    meta: [
      {
        title: "Lecznica",
      },
    ],
  }),
})

// Podstrona: Lecznica. Na razie pusta, po prawej widać jej grafikę
// (SideArt w _layout.tsx, ścieżka w src/lib/art.ts).
function Infirmary() {
  return null
}
