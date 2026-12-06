import { useQuery } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useEffect, useState } from "react"

import { GameService } from "@/client"
import { artifactImage } from "@/lib/art"
import { closeWelcome, useWelcomePending } from "@/lib/welcome"

/**
 * Biała ramka przy pierwszym logowaniu do gry: gracz dostał na start swój
 * pierwszy artefakt (artefakt miesiąca urodzenia, w ekwipunku). Zamyka się
 * przyciskiem, klawiszem Escape albo przejściem do ekwipunku.
 */
export function WelcomeArtifact() {
  const pending = useWelcomePending()
  const navigate = useNavigate()
  const { data: artifacts } = useQuery({
    queryKey: ["game", "artifacts", "welcome"],
    enabled: pending,
    queryFn: async () => (await GameService.readArtifacts()).data,
  })
  const definition = artifacts?.[0]?.definition
  const [missing, setMissing] = useState(false)

  useEffect(() => {
    if (!pending) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeWelcome()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [pending])

  // konto bez artefaktu (np. bez daty urodzenia): bez powitania
  useEffect(() => {
    if (pending && artifacts && artifacts.length === 0) closeWelcome()
  }, [pending, artifacts])

  if (!pending || !definition) return null
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      data-testid="welcome-overlay"
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="welcome-title"
        data-testid="welcome-artifact"
        data-artifact={definition.id}
        className="flex w-full max-w-lg flex-col items-center gap-4 rounded-xl border-4 border-white bg-sadza/95 px-8 py-7 text-center font-gothic text-posciel shadow-[0_0_40px_rgba(255,255,255,0.25)]"
      >
        <h2 id="welcome-title" className="text-3xl text-white">
          Witaj w grze!
        </h2>
        <p className="text-lg">Na start dostałeś swój pierwszy artefakt:</p>
        {missing ? null : (
          <img
            src={artifactImage(definition.id)}
            alt=""
            draggable={false}
            className="size-32 object-contain drop-shadow-[0_0_12px_rgba(255,255,255,0.35)]"
            onError={() => setMissing(true)}
          />
        )}
        <p data-testid="welcome-artifact-name" className="text-2xl text-swieca">
          {definition.name}
        </p>
        <p className="text-sm text-posciel/80">{definition.description}</p>
        <p className="text-sm text-posciel/70">
          Znajdziesz go w ekwipunku. Przeciągnij go na bohatera, aby z niego
          korzystać.
        </p>
        <div className="flex gap-3">
          <button
            type="button"
            data-testid="welcome-inventory"
            onClick={() => {
              closeWelcome()
              navigate({ to: "/items" })
            }}
            className="rounded-sm border border-white bg-ostrzezenie px-5 py-1 text-lg transition-colors hover:bg-swieca"
          >
            Do ekwipunku
          </button>
          <button
            type="button"
            data-testid="welcome-close"
            onClick={closeWelcome}
            className="rounded-sm border border-white/70 bg-sadza px-5 py-1 text-lg transition-colors hover:bg-popiol"
          >
            Zamknij
          </button>
        </div>
      </section>
    </div>
  )
}
