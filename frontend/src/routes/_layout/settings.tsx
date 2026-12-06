import { createFileRoute } from "@tanstack/react-router"

import { panelClass } from "@/components/Common/GameAuthLayout"
import ChangePassword from "@/components/UserSettings/ChangePassword"
import DeleteAccount from "@/components/UserSettings/DeleteAccount"
import SoundSettings from "@/components/UserSettings/SoundSettings"
import UserInformation from "@/components/UserSettings/UserInformation"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"

const tabsConfig = [
  { value: "my-profile", title: "My profile", component: UserInformation },
  { value: "password", title: "Password", component: ChangePassword },
  { value: "sound", title: "Dźwięk", component: SoundSettings },
  { value: "danger-zone", title: "Danger zone", component: DeleteAccount },
]

export const Route = createFileRoute("/_layout/settings")({
  component: UserSettings,
  head: () => ({
    meta: [
      {
        title: "Settings - FastAPI Template",
      },
    ],
  }),
})

function UserSettings() {
  const { user: currentUser } = useAuth()
  const finalTabs = tabsConfig

  if (!currentUser) {
    return null
  }

  return (
    // ramka na środku grafiki (wysokość ekranu minus górny pasek i odstępy)
    <div className="flex min-h-[calc(100svh-15rem)] items-center justify-center md:min-h-[calc(100svh-16rem)]">
      <div
        className={`flex w-full max-w-xl flex-col gap-6 p-6 font-gothic text-lg text-posciel md:p-8 ${panelClass}`}
      >
        <div>
          <h1 className="text-3xl tracking-wider">User Settings</h1>
          <p className="text-jarzeniowka/80">
            Manage your account settings and preferences
          </p>
        </div>

        <Tabs defaultValue="my-profile">
          <TabsList>
            {finalTabs.map((tab) => (
              <TabsTrigger key={tab.value} value={tab.value}>
                {tab.title}
              </TabsTrigger>
            ))}
          </TabsList>
          {finalTabs.map((tab) => (
            <TabsContent key={tab.value} value={tab.value}>
              <tab.component />
            </TabsContent>
          ))}
        </Tabs>
      </div>
    </div>
  )
}
