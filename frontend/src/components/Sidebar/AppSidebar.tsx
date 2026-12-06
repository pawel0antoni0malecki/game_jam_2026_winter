import {
  Beer,
  Brain,
  Briefcase,
  Compass,
  Hammer,
  HeartPulse,
  Home,
  Swords,
  Users,
} from "lucide-react"

import { Sidebar, SidebarContent, SidebarFooter } from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import {
  ARENA_ART,
  BLACKSMITH_ART,
  DASHBOARD_ART,
  EXPEDITION_ART,
  INFIRMARY_ART,
  INVENTORY_ART,
  PSYCHIATRIC_ART,
  TAVERN_ART,
} from "@/lib/art"
import { type Item, Main } from "./Main"
import { User } from "./User"

const baseItems: Item[] = [
  {
    icon: Home,
    title: "Dashboard",
    path: "/",
    // ta sama grafika co po prawej stronie ekranu (SideArt)
    image: DASHBOARD_ART,
  },
  {
    icon: Briefcase,
    title: "Items",
    path: "/items",
    // grafika ekwipunku: frontend/public/assets/art/ekwipunek.png
    image: INVENTORY_ART,
  },
  // budynki: grafiki w frontend/public/assets/art/ (ścieżki w src/lib/art.ts);
  // dopóki pliku nie ma, w ramce widać nazwę
  {
    icon: HeartPulse,
    title: "Lecznica",
    path: "/infirmary",
    image: INFIRMARY_ART,
  },
  {
    icon: Brain,
    title: "Psychiatryk",
    path: "/psychiatric",
    image: PSYCHIATRIC_ART,
  },
  { icon: Hammer, title: "Kowal", path: "/blacksmith", image: BLACKSMITH_ART },
  { icon: Beer, title: "Karczma", path: "/tavern", image: TAVERN_ART },
  { icon: Swords, title: "Arena", path: "/arena", image: ARENA_ART },
  {
    icon: Compass,
    title: "Ekspedycja",
    path: "/expedition",
    image: EXPEDITION_ART,
  },
]

export function AppSidebar() {
  const { user: currentUser } = useAuth()

  const items = currentUser?.is_superuser
    ? [...baseItems, { icon: Users, title: "Admin", path: "/admin" }]
    : baseItems

  return (
    <Sidebar collapsible="icon">
      <SidebarContent>
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
