// Efekty dźwiękowe gry (suwak „Efekty” w Ustawieniach → Dźwięk). Pliki:
// public/assets/sounds/effects/. Web Audio: plik pobrany i zdekodowany raz,
// potem grany z pamięci (wiele naraz, bez opóźnienia).

import { getVolume } from "@/hooks/useVolume"

export const EFFECTS = {
  bow: "/assets/sounds/effects/luk.mp3",
  sword: "/assets/sounds/effects/miecz.mp3",
  magic: "/assets/sounds/effects/magia.mp3",
} as const
export type Effect = keyof typeof EFFECTS

let context: AudioContext | null = null
const buffers = new Map<string, Promise<AudioBuffer>>()

function load(ctx: AudioContext, src: string) {
  let buffer = buffers.get(src)
  if (!buffer) {
    buffer = fetch(src)
      .then((r) => {
        if (!r.ok) throw new Error(`Brak dźwięku: ${src}`)
        return r.arrayBuffer()
      })
      .then((data) => ctx.decodeAudioData(data))
    buffer.catch(() => buffers.delete(src))
    buffers.set(src, buffer)
  }
  return buffer
}

/**
 * Odtwarza efekt z głośnością suwaka „Efekty” (0: cisza). delay: opóźnienie
 * w sekundach. Zwraca obietnicę spełnioną, gdy dźwięk się skończy (od razu,
 * gdy nie gra). Przeglądarka testów bez dźwięku, chyba że test go chce
 * (window.__forceSound); każde odtworzenie jest zapisywane
 * w window.__soundLog (podgląd w testach).
 */
export function playEffect(effect: Effect, delay = 0): Promise<void> {
  const w = window as unknown as {
    __forceSound?: boolean
    __soundLog?: { effect: Effect; volume: number }[]
  }
  if (navigator.webdriver && !w.__forceSound) return Promise.resolve()
  const volume = getVolume("effects")
  w.__soundLog ??= []
  w.__soundLog.push({ effect, volume })
  if (volume <= 0) return Promise.resolve()
  context ??= new AudioContext()
  const ctx = context
  void ctx.resume().catch(() => {})
  return load(ctx, EFFECTS[effect])
    .then(
      (buffer) =>
        new Promise<void>((resolve) => {
          const source = ctx.createBufferSource()
          const gain = ctx.createGain()
          gain.gain.value = volume
          source.buffer = buffer
          source.connect(gain).connect(ctx.destination)
          source.onended = () => resolve()
          source.start(ctx.currentTime + delay)
          // zablokowany dźwięk (bez kliknięcia) nie zatrzymuje gry na długo
          setTimeout(resolve, (delay + buffer.duration) * 1000 + 500)
        }),
    )
    .catch(() => {})
}
