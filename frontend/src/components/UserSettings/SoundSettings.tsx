import type { LucideIcon } from "lucide-react"
import { Music, Sparkles, Volume2, VolumeX } from "lucide-react"

import { type SoundChannel, setVolume, useVolumes } from "@/hooks/useVolume"

const SLIDERS: {
  channel: SoundChannel
  label: string
  hint: string
  icon: LucideIcon
}[] = [
  {
    channel: "effects",
    label: "Efekty",
    hint: "Ciosy, kliknięcia, złoto, kuźnia",
    icon: Sparkles,
  },
  {
    channel: "music",
    label: "Tło",
    hint: "Muzyka w mieście, w lochu i podczas walki",
    icon: Music,
  },
  {
    channel: "voice",
    label: "Mowa",
    hint: "Głosy bohaterów i przeciwników",
    icon: Volume2,
  },
]

/** Ustawienia głośności: osobny suwak dla każdej części dźwięku gry. */
export default function SoundSettings() {
  const volumes = useVolumes()
  return (
    <div data-testid="sound-settings" className="space-y-5 pt-2">
      {SLIDERS.map(({ channel, label, hint, icon: Icon }) => {
        const value = volumes[channel]
        const id = `volume-${channel}`
        return (
          <div key={channel} className="space-y-1.5">
            <div className="flex items-center gap-2">
              {value === 0 ? (
                <VolumeX className="size-5 text-posciel/50" aria-hidden />
              ) : (
                <Icon className="size-5 text-swieca" aria-hidden />
              )}
              <label htmlFor={id} className="text-xl">
                {label}
              </label>
              <output
                htmlFor={id}
                data-testid={`${id}-value`}
                className="ml-auto tabular-nums text-swieca"
              >
                {value}%
              </output>
            </div>
            <input
              id={id}
              data-testid={id}
              type="range"
              min={0}
              max={100}
              step={1}
              value={value}
              onChange={(e) => setVolume(channel, Number(e.target.value))}
              className="w-full cursor-pointer accent-[#e0b34a]"
            />
            <p className="text-sm text-posciel/60">{hint}</p>
          </div>
        )
      })}
    </div>
  )
}
