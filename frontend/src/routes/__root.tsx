import { createRootRoute, HeadContent, Outlet } from "@tanstack/react-router"
import { BackgroundMusic } from "@/components/Common/BackgroundMusic"
import ErrorComponent from "@/components/Common/ErrorComponent"
import NotFound from "@/components/Common/NotFound"

export const Route = createRootRoute({
  component: () => (
    <>
      <HeadContent />
      {/* muzyka tła od startu gry, na każdym ekranie */}
      <BackgroundMusic />
      <Outlet />
    </>
  ),
  notFoundComponent: () => <NotFound />,
  errorComponent: () => <ErrorComponent />,
})
