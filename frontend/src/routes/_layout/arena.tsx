import { createFileRoute } from "@tanstack/react-router"

import { ArenaBattle } from "@/components/Arena/Arena"

export const Route = createFileRoute("/_layout/arena")({
  component: Arena,
  head: () => ({
    meta: [
      {
        title: "Arena",
      },
    ],
  }),
})

// Podstrona: Arena. Pola i „Walcz” są na grafice (SideArt w _layout.tsx);
// tu tylko walka na całym ekranie, gdy serwer dobierze przeciwnika.
function Arena() {
  return <ArenaBattle />
}
