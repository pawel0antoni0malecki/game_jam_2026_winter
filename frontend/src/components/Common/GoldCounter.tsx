import { Coins } from "lucide-react"

import { usePlayer } from "@/hooks/usePlayer"

/** Złoto gracza w nagłówku każdego ekranu. */
export function GoldCounter() {
  const { data: player } = usePlayer()
  if (!player) return null

  return (
    <div
      data-testid="gold"
      title="Złoto"
      className="flex items-center gap-2 rounded-lg border border-popiol/70 bg-sadza/80 px-3 py-1 font-gothic text-lg text-posciel shadow-md backdrop-blur-[2px]"
    >
      <Coins className="size-5 text-swieca" aria-hidden />
      <span data-testid="gold-amount" className="text-swieca">
        {player.gold.toLocaleString("pl-PL")}
      </span>
      <span className="text-posciel/80">złota</span>
    </div>
  )
}
