import { useQuery } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useEffect } from "react"

import { GameService } from "@/client"
import { artifactImage } from "@/lib/art"
import {
  closeExpeditionRewards,
  useExpeditionRewards,
} from "@/lib/expeditionRewards"

/** „3 artefakty”, „1 artefakt”, „5 artefaktów”. */
export function artifactsLabel(n: number): string {
  if (n === 1) return "1 artefakt"
  const last = n % 10
  const teen = n % 100 >= 12 && n % 100 <= 14
  return `${n} ${last >= 2 && last <= 4 && !teen ? "artefakty" : "artefaktów"}`
}

/**
 * Biała ramka po udanej wyprawie: ile artefaktów gracz dostał i jakie
 * (obrazek, nazwa, opis). Zamyka się przyciskiem, klawiszem Escape albo
 * przejściem do ekwipunku.
 */
export function ExpeditionRewards() {
  const rewards = useExpeditionRewards()
  const navigate = useNavigate()
  const { data: catalog } = useQuery({
    queryKey: ["game", "catalog", "artifacts"],
    enabled: !!rewards,
    staleTime: Number.POSITIVE_INFINITY,
    queryFn: async () => (await GameService.readArtifactCatalog()).data,
  })

  useEffect(() => {
    if (!rewards) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeExpeditionRewards()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [rewards])

  if (!rewards || !catalog) return null
  const count = rewards.artifacts.length
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      data-testid="expedition-rewards-overlay"
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="expedition-rewards-title"
        data-testid="expedition-rewards"
        data-count={count}
        className="flex max-h-[90svh] w-full max-w-3xl flex-col items-center gap-4 overflow-y-auto rounded-xl border-4 border-white bg-sadza/95 px-8 py-7 text-center font-gothic text-posciel shadow-[0_0_40px_rgba(255,255,255,0.25)]"
      >
        <h2 id="expedition-rewards-title" className="text-3xl text-white">
          Wyprawa zakończona!
        </h2>
        <p data-testid="expedition-rewards-text" className="text-xl">
          {count > 0
            ? `Dostałeś ${artifactsLabel(count)}:`
            : "Tym razem bez artefaktów."}
        </p>
        <ul className="flex flex-wrap justify-center gap-4">
          {rewards.artifacts.map((id, i) => {
            const def = catalog.find((d) => d.id === id)
            return (
              <li
                // biome-ignore lint/suspicious/noArrayIndexKey: ten sam artefakt może wypaść kilka razy
                key={`${id}-${i}`}
                data-testid="expedition-reward-artifact"
                data-artifact={id}
                className="flex w-48 flex-col items-center gap-1 rounded-lg border border-white/40 bg-[#141318] p-3"
              >
                <img
                  src={artifactImage(id)}
                  alt=""
                  draggable={false}
                  className="size-24 object-contain"
                  onError={(e) => {
                    e.currentTarget.style.visibility = "hidden"
                  }}
                />
                <p className="text-lg text-swieca">{def?.name ?? `#${id}`}</p>
                <p className="text-xs text-posciel/70">{def?.description}</p>
              </li>
            )
          })}
        </ul>
        {rewards.chest.length > 0 && (
          <p data-testid="expedition-rewards-chest" className="text-sm">
            W skrzyni: {rewards.chest.join(", ")}
          </p>
        )}
        {rewards.playerLevelUps > 0 && (
          <p className="text-sm text-swieca">
            Awans gracza: +{rewards.playerLevelUps} poziom
          </p>
        )}
        <p className="text-sm text-posciel/70">
          Artefakty czekają w ekwipunku.
        </p>
        <div className="flex gap-3">
          <button
            type="button"
            data-testid="expedition-rewards-inventory"
            onClick={() => {
              closeExpeditionRewards()
              navigate({ to: "/items" })
            }}
            className="rounded-sm border border-white bg-ostrzezenie px-5 py-1 text-lg transition-colors hover:bg-swieca"
          >
            Do ekwipunku
          </button>
          <button
            type="button"
            data-testid="expedition-rewards-close"
            onClick={closeExpeditionRewards}
            className="rounded-sm border border-white/70 bg-sadza px-5 py-1 text-lg transition-colors hover:bg-popiol"
          >
            Zamknij
          </button>
        </div>
      </section>
    </div>
  )
}
