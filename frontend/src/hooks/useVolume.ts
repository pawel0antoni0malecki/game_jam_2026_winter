import { useSyncExternalStore } from "react"

// Głośność trzech części dźwięku gry (0-100), zapisywana w przeglądarce.
// Pliki: public/assets/sounds/effects (efekty), music (tło), voice (mowa).
export type SoundChannel = "effects" | "music" | "voice"
export type Volumes = Record<SoundChannel, number>

export const DEFAULT_VOLUMES: Volumes = { effects: 80, music: 60, voice: 80 }
const KEY = "game-volume"

function read(): Volumes {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "{}")
    const volumes = { ...DEFAULT_VOLUMES }
    for (const channel of Object.keys(volumes) as SoundChannel[]) {
      const v = Number(saved?.[channel])
      if (Number.isFinite(v)) volumes[channel] = clamp(v)
    }
    return volumes
  } catch {
    return { ...DEFAULT_VOLUMES }
  }
}

const clamp = (v: number) => Math.max(0, Math.min(100, Math.round(v)))

let current: Volumes | null = null
const listeners = new Set<() => void>()
const snapshot = () => {
  current ??= read()
  return current
}

export function setVolume(channel: SoundChannel, value: number) {
  current = { ...snapshot(), [channel]: clamp(value) }
  localStorage.setItem(KEY, JSON.stringify(current))
  for (const listener of listeners) listener()
}

/** Głośność części dźwięku jako 0..1 (np. audio.volume = getVolume("music")). */
export const getVolume = (channel: SoundChannel) => snapshot()[channel] / 100

/** Powiadomienie o zmianie suwaków (poza Reactem, np. odtwarzany głos). */
export function subscribeVolumes(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function useVolumes(): Volumes {
  return useSyncExternalStore(subscribeVolumes, snapshot)
}
