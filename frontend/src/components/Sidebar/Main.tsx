import { Link as RouterLink, useRouterState } from "@tanstack/react-router"
import type { LucideIcon } from "lucide-react"

import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import { useImageAvailable } from "@/hooks/useImageAvailable"
import { cn } from "@/lib/utils"

// Grafika ramki przycisków Dashboard / Items / Admin na lewym pasku.
// Plik wrzuć do frontend/public/assets/frames/ (najlepiej PNG z przezroczystymi
// brzegami, poziomy w proporcjach ok. 9:4, np. 450x200). Grafika jest
// rozciągana na cały przycisk. Dopóki pliku nie ma, przyciski wyglądają jak dotąd.
const BUTTON_FRAME = "/assets/frames/panel.png"

export type Item = {
  icon: LucideIcon
  title: string
  path: string
  // grafika w środku ramki zamiast ikonki i napisu (napis zostaje dla
  // czytników ekranu i jako podpowiedź po zwinięciu paska)
  image?: string
}

/**
 * Grafika w wewnętrznym polu ramki (brzegi ramki panel.png to ok. 8% z boków
 * i 13% z góry i dołu). Gdy pliku nie ma, w ramce widać nazwę podstrony.
 */
function InsetImage({
  src,
  framed,
  title,
}: {
  src: string
  framed: boolean
  title: string
}) {
  const available = useImageAvailable(src)
  if (!available) {
    return (
      <span
        aria-hidden
        data-testid="frame-title"
        className="pointer-events-none absolute inset-0 flex items-center justify-center font-gothic text-2xl tracking-wide text-posciel [text-shadow:0_1px_3px_rgba(11,11,13,0.9)] group-data-[collapsible=icon]:hidden"
      >
        {title}
      </span>
    )
  }
  return (
    <img
      src={src}
      alt=""
      className={cn(
        "pointer-events-none absolute rounded-sm object-cover group-data-[collapsible=icon]:hidden",
        framed ? "inset-x-[8%] inset-y-[13%]" : "inset-0",
      )}
      style={{
        width: framed ? "84%" : "100%",
        height: framed ? "74%" : "100%",
      }}
    />
  )
}

interface MainProps {
  items: Item[]
}

export function Main({ items }: MainProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const router = useRouterState()
  const currentPath = router.location.pathname
  const hasFrame = useImageAvailable(BUTTON_FRAME)

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }

  return (
    // pt-6: odstęp pierwszego przycisku od góry ekranu
    <SidebarGroup className="pt-6">
      <SidebarGroupContent>
        {/* gap-4: odstęp między przyciskami (domyślnie gap-1) */}
        <SidebarMenu className="gap-4">
          {items.map((item) => {
            const isActive = currentPath === item.path

            return (
              <SidebarMenuItem key={item.title}>
                <SidebarMenuButton
                  tooltip={item.title}
                  isActive={isActive}
                  // 3x wyższe niż domyślne h-8 i o 10% węższe, wyśrodkowane;
                  // po zwinięciu paska zostaje mała ikonka (size-8! w sidebar.tsx)
                  className={cn(
                    "relative mx-auto h-24 w-[90%]",
                    // z grafiką: ramka zamiast tła, rozjaśnienie przy najechaniu
                    // i na aktywnej stronie; po zwinięciu paska bez grafiki
                    hasFrame &&
                      "bg-transparent bg-[length:100%_100%] bg-no-repeat px-6 hover:bg-transparent hover:brightness-125 active:bg-transparent data-[active=true]:bg-transparent data-[active=true]:brightness-125 group-data-[collapsible=icon]:bg-none",
                  )}
                  style={
                    hasFrame
                      ? { backgroundImage: `url(${BUTTON_FRAME})` }
                      : undefined
                  }
                  asChild
                >
                  <RouterLink to={item.path} onClick={handleMenuClick}>
                    {item.image ? (
                      <>
                        <InsetImage
                          src={item.image}
                          framed={hasFrame}
                          title={item.title}
                        />
                        {/* ikonka tylko po zwinięciu paska */}
                        <item.icon className="hidden group-data-[collapsible=icon]:block" />
                        <span className="sr-only">{item.title}</span>
                      </>
                    ) : (
                      <>
                        <item.icon />
                        <span>{item.title}</span>
                      </>
                    )}
                  </RouterLink>
                </SidebarMenuButton>
              </SidebarMenuItem>
            )
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}
