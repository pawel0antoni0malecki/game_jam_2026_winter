import { useEffect } from "react"

import { getVolume, useVolumes } from "@/hooks/useVolume"

// Muzyka tła gry: zapętlona od startu gry, głośność z suwaka „Tło”
// (Ustawienia → Dźwięk).
export const MUSIC_SRC = "/assets/sounds/music/tlo.mp3"

/** Stan muzyki do podglądu (testy, konsola: window.__music). */
interface MusicState {
  src: string
  loop: boolean
  playing: boolean
  volume: number
}

// Web Audio: plik pobrany i zdekodowany raz, grany z pamięci w pętli (bez
// przerwy na początku pętli i bez połączenia otwartego przez całą grę).
// Odtwarzacz trzymany w window: podmiana kodu w trakcie gry (serwer
// deweloperski) używa tego samego, a nie zostawia starego grającego obok.
interface Player {
  context: AudioContext
  gain: GainNode
  started: Promise<void> | null
  state: MusicState
  // ściszenie na czas mowy (1: bez ściszenia)
  duck: number
}

function audio(): Player {
  const w = window as unknown as { __gameMusic?: Player; __music?: MusicState }
  if (!w.__gameMusic) {
    const context = new AudioContext()
    const gain = context.createGain()
    const state: MusicState = {
      src: MUSIC_SRC,
      loop: true,
      playing: false,
      volume: getVolume("music"),
    }
    gain.gain.value = state.volume
    gain.connect(context.destination)
    const player: Player = {
      context,
      gain,
      started: null,
      state,
      duck: 1,
    }
    context.onstatechange = () => {
      state.playing = context.state === "running" && player.started !== null
    }
    w.__gameMusic = player
    // podgląd w testach i konsoli
    w.__music = state
  }
  return w.__gameMusic
}

/** Głośność muzyki 0..1 (suwak „Tło”): zmiana od razu, bez trzasków. */
function applyVolume(volume: number) {
  const w = window as unknown as { __gameMusic?: Player }
  const player = w.__gameMusic
  if (!player) return
  player.state.volume = volume
  const { gain, context } = player
  gain.gain.cancelScheduledValues(context.currentTime)
  gain.gain.setValueAtTime(volume * player.duck, context.currentTime)
}

/** Ściszenie muzyki na czas mowy (np. 0.35), 1: z powrotem do suwaka. */
export function duckMusic(factor: number) {
  const w = window as unknown as { __gameMusic?: Player }
  const player = w.__gameMusic
  if (!player) return
  player.duck = factor
  const { gain, context } = player
  gain.gain.cancelScheduledValues(context.currentTime)
  gain.gain.setTargetAtTime(
    player.state.volume * factor,
    context.currentTime,
    0.25,
  )
}

/** Pobranie, zdekodowanie i start pętli (raz na całą grę). */
function start() {
  const player = audio()
  const { context, gain, state } = player
  player.started ??= fetch(MUSIC_SRC)
    .then((r) => {
      if (!r.ok) throw new Error(`Brak muzyki tła: ${MUSIC_SRC}`)
      return r.arrayBuffer()
    })
    .then((data) => context.decodeAudioData(data))
    .then((buffer) => {
      const source = context.createBufferSource()
      source.buffer = buffer
      source.loop = true
      source.connect(gain)
      source.start()
      state.playing = context.state === "running"
    })
  return player.started
}

/**
 * Włącza muzykę tła od razu po starcie gry. Przeglądarki nie pozwalają
 * grać dźwięku, zanim użytkownik czegoś nie kliknie albo nie naciśnie
 * klawisza: wtedy muzyka rusza przy pierwszym takim działaniu.
 */
export function BackgroundMusic() {
  const { music } = useVolumes()

  useEffect(() => {
    // w przeglądarce sterowanej przez testy bez muzyki (pobieranie
    // i dekodowanie pliku w każdym teście spowalnia całą serię), chyba że
    // test jej chce: window.__forceMusic
    const w = window as unknown as { __forceMusic?: boolean }
    if (navigator.webdriver && !w.__forceMusic) return
    const { context } = audio()
    const events = ["pointerdown", "keydown", "touchstart"] as const
    const stopWaiting = () => {
      for (const e of events) window.removeEventListener(e, unlock)
    }
    const unlock = () => {
      void context.resume().then(() => {
        if (context.state === "running") stopWaiting()
      })
    }
    start().catch(() => {})
    // od razu; gdy przeglądarka blokuje, przy pierwszym kliknięciu / klawiszu
    void context.resume().catch(() => {})
    if (context.state !== "running")
      for (const e of events) window.addEventListener(e, unlock)
    return stopWaiting
  }, [])

  // zmiana suwaka „Tło” słychać od razu
  useEffect(() => {
    applyVolume(music / 100)
  }, [music])

  return null
}
