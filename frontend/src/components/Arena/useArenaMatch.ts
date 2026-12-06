import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useCallback, useEffect, useRef, useState } from "react"

import { type ArenaMatchPublic, ArenaService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { PLAYER_QUERY_KEY } from "@/hooks/usePlayer"
import { isStale, POLL_MS } from "@/lib/arena"
import { heroSound } from "@/lib/combat"
import { playEffect } from "@/lib/sound"
import { extractErrorMessage } from "@/utils"

export const ARENA_STATUS_KEY = ["arena", "status"]

/** Stan kolejki areny: czeka (odpytywanie co 0,5 s) / walka / nic. */
export function useArenaStatus() {
  return useQuery({
    queryKey: ARENA_STATUS_KEY,
    queryFn: async () => (await ArenaService.readStatus()).data,
    refetchInterval: (q) =>
      q.state.data?.status === "waiting" ? POLL_MS : false,
  })
}

/** Podświetlenie ruchu: kto działa (złoto) i w kogo (czerwień). */
export interface ArenaHighlight {
  actor: string | null
  targets: string[]
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))
const stepPause = () =>
  (window as unknown as { __stepMs?: number }).__stepMs ?? 700

/**
 * Walka na arenie: stan z serwera. Co 0,5 s pytanie o wersję stanu; gdy
 * serwer ma nowszą niż klient, pobranie całego stanu. Klient wysyła tylko
 * akcje (kto, czym, w kogo); skutki liczy serwer.
 */
export function useArenaMatch(matchId: number) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const [match, setMatch] = useState<ArenaMatchPublic | null>(null)
  const [highlight, setHighlight] = useState<ArenaHighlight | null>(null)
  const [deadline, setDeadline] = useState(0)
  const [sending, setSending] = useState(false)
  const version = useRef<number | null>(null)
  const lastSeq = useRef<number | null>(null)
  const queue = useRef(Promise.resolve())

  /** Nowe wpisy dziennika: podświetlenie i dźwięk, jeden po drugim. */
  const animate = useCallback((m: ArenaMatchPublic) => {
    const seen = lastSeq.current
    const fresh = m.log.filter((e) => seen !== null && e.seq > seen)
    lastSeq.current = m.log[m.log.length - 1]?.seq ?? lastSeq.current ?? 0
    for (const e of fresh) {
      if (e.type !== "action") continue
      queue.current = queue.current.then(async () => {
        setHighlight({
          actor: e.actor ?? null,
          targets: (e.targets ?? []).map((t) => t.uid),
        })
        const actor = m.units.find((u) => u.uid === e.actor)
        const sfx = heroSound(actor?.class_id, e.skill_id ?? 0)
        await Promise.allSettled([
          sfx ? playEffect(sfx) : Promise.resolve(),
          wait(stepPause()),
        ])
        setHighlight(null)
      })
    }
  }, [])

  const apply = useCallback(
    (m: ArenaMatchPublic) => {
      if (version.current !== null && m.version < version.current) return
      version.current = m.version
      setDeadline(Date.now() + m.seconds_left * 1000)
      animate(m)
      setMatch(m)
      if (m.status === "finished") {
        // złoto za walkę: nowy stan gracza
        void queryClient.invalidateQueries({ queryKey: PLAYER_QUERY_KEY })
        void queryClient.invalidateQueries({ queryKey: ARENA_STATUS_KEY })
      }
    },
    [animate, queryClient],
  )

  const fetchMatch = useCallback(async () => {
    const m = (await ArenaService.readMatch({ path: { match_id: matchId } }))
      .data
    apply(m)
  }, [matchId, apply])

  // pierwsze wczytanie i odpytywanie wersji co 0,5 s
  const finished = match?.status === "finished"
  useEffect(() => {
    if (finished) return
    let stop = false
    let busy = false
    const tick = async () => {
      if (busy || stop) return
      busy = true
      try {
        const v = (
          await ArenaService.readVersion({ path: { match_id: matchId } })
        ).data
        if (stop) return
        if (isStale(version.current, v.version)) await fetchMatch()
        else setDeadline(Date.now() + v.seconds_left * 1000)
      } catch (e) {
        console.error("Arena: odpytanie serwera", e)
      } finally {
        busy = false
      }
    }
    void tick()
    const id = setInterval(tick, POLL_MS)
    return () => {
      stop = true
      clearInterval(id)
    }
  }, [matchId, finished, fetchMatch])

  /** Ruch bohaterem: serwer liczy skutki i odsyła nowy stan. */
  const act = async (unit: string, skillId: number, target: string | null) => {
    if (sending) return false
    setSending(true)
    try {
      const m = (
        await ArenaService.action({
          path: { match_id: matchId },
          body: { unit, skill_id: skillId, target },
        })
      ).data
      apply(m)
      return true
    } catch (e) {
      showErrorToast(extractErrorMessage(e as Error))
      void fetchMatch()
      return false
    } finally {
      setSending(false)
    }
  }

  return { match, highlight, deadline, act, sending }
}
