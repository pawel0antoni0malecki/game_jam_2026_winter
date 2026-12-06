// Mowa w grze (suwak „Mowa” w Ustawieniach → Dźwięk). Na razie jedno
// nagranie: wprowadzenie przy pierwszym logowaniu do gry.

import { duckMusic } from "@/components/Common/BackgroundMusic"
import { getVolume, subscribeVolumes } from "@/hooks/useVolume"

export const INTRO_SRC = "/assets/sounds/wprowadzenie.mp3"

/** Stan mowy do podglądu (testy, konsola: window.__voice). */
interface VoiceState {
  src: string
  playing: boolean
  ended: boolean
  volume: number
}

// muzyka ściszona na czas mowy
const MUSIC_UNDER_VOICE = 0.35

/**
 * Odtwarza nagranie mowy raz (Web Audio: plik pobrany i zdekodowany, bez
 * otwartego połączenia). Głośność z suwaka „Mowa”, zmiana słyszalna od
 * razu. Gdy przeglądarka blokuje dźwięk, rusza przy pierwszym kliknięciu
 * albo klawiszu. Muzyka tła ściszona do końca nagrania.
 */
export function playVoice(src: string) {
  // przeglądarka testów: bez mowy, chyba że test jej chce (__forceVoice)
  const w = window as unknown as {
    __forceVoice?: boolean
    __voice?: VoiceState
  }
  if (navigator.webdriver && !w.__forceVoice) return
  const context = new AudioContext()
  const gain = context.createGain()
  const state: VoiceState = {
    src,
    playing: false,
    ended: false,
    volume: getVolume("voice"),
  }
  w.__voice = state
  gain.gain.value = state.volume
  gain.connect(context.destination)
  const unsubscribe = subscribeVolumes(() => {
    state.volume = getVolume("voice")
    gain.gain.setValueAtTime(state.volume, context.currentTime)
  })

  const events = ["pointerdown", "keydown", "touchstart"] as const
  const stopWaiting = () => {
    for (const e of events) window.removeEventListener(e, unlock)
  }
  const unlock = () => {
    void context.resume().then(() => {
      if (context.state === "running") stopWaiting()
    })
  }
  const finish = () => {
    state.playing = false
    state.ended = true
    stopWaiting()
    unsubscribe()
    duckMusic(1)
    void context.close()
  }

  fetch(src)
    .then((r) => {
      if (!r.ok) throw new Error(`Brak nagrania: ${src}`)
      return r.arrayBuffer()
    })
    .then((data) => context.decodeAudioData(data))
    .then((buffer) => {
      const source = context.createBufferSource()
      source.buffer = buffer
      source.connect(gain)
      source.onended = finish
      source.start()
      duckMusic(MUSIC_UNDER_VOICE)
      const running = () => {
        state.playing = context.state === "running" && !state.ended
      }
      context.onstatechange = running
      running()
    })
    .catch(finish)

  void context.resume().catch(() => {})
  if (context.state !== "running")
    for (const e of events) window.addEventListener(e, unlock)
}

/** Wprowadzenie do gry: tylko przy pierwszym logowaniu (nowy profil). */
export const playIntro = () => playVoice(INTRO_SRC)
