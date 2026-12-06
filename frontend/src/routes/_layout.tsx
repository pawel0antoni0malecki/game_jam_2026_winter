import {
  createFileRoute,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router"

import { GoldCounter } from "@/components/Common/GoldCounter"
import { PlayerNotices } from "@/components/Common/PlayerNotices"
import { ArtHotspots, SideArt } from "@/components/Common/SideArt"
import { ExpeditionRewards } from "@/components/Dungeon/ExpeditionRewards"
import { HeroBar } from "@/components/Heroes/HeroBar"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { WelcomeArtifact } from "@/components/Welcome/WelcomeArtifact"
import { isLoggedIn } from "@/hooks/useAuth"
import { usePlayer } from "@/hooks/usePlayer"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function Layout() {
  // po zalogowaniu: profil gry (przy pierwszym logowaniu zakładany automatycznie)
  usePlayer()
  // w lochu (podczas wyprawy) tylko mapa: bez lewego paska z budynkami
  // i bez paska bohaterów na dole
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const inDungeon = pathname === "/dungeon"

  return (
    <SidebarProvider>
      {!inDungeon && <AppSidebar />}
      {/* h-svh: ekran bez przewijania; grafika kończy się nad paskiem bohaterów.
          min-w-0: nie rozszerza się do szerokości paska (pasek się przewija) */}
      <SidebarInset className="h-svh min-w-0">
        <div className="relative flex min-h-0 flex-1 flex-col">
          {/* grafika na całej prawej części ekranu, pod treścią strony */}
          <SideArt />
          {/* nad grafiką i jej miejscami (z-30), ale mysz łapią tylko przyciski:
              pod pustą częścią nagłówka działają miejsca na grafice */}
          <header className="pointer-events-none sticky top-0 z-30 flex h-16 shrink-0 items-center gap-2 px-4 [&>*]:pointer-events-auto">
            {!inDungeon && (
              <SidebarTrigger className="-ml-1 text-muted-foreground" />
            )}
            {/* złoto gracza w prawym górnym rogu */}
            <div className="ml-auto">
              <GoldCounter />
            </div>
          </header>
          <main className="relative z-10 min-h-0 flex-1 overflow-y-auto p-6 md:p-8">
            <div className="mx-auto max-w-7xl">
              <Outlet />
            </div>
          </main>
          {/* podświetlane miejsca na grafice (np. przegródki ekwipunku) */}
          <ArtHotspots />
        </div>
        {/* bohaterowie gracza na każdym ekranie */}
        {!inDungeon && <HeroBar />}
        <WelcomeArtifact />
        <ExpeditionRewards />
        <PlayerNotices />
      </SidebarInset>
    </SidebarProvider>
  )
}
