import { createFileRoute } from "@tanstack/react-router"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Dashboard - FastAPI Template",
      },
    ],
  }),
})

// Strona główna po zalogowaniu: na razie pusta, widać tylko grafikę tła
// (SideArt w _layout.tsx).
function Dashboard() {
  return null
}
