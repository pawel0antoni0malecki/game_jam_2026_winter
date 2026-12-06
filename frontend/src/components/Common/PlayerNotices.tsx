import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect } from "react"

import { GameService } from "@/client"
import { usePlayer } from "@/hooks/usePlayer"

export const NOTICES_KEY = ["game", "notices"]

/**
 * Biała ramka z powiadomieniem serwera, np. „Wszyscy twoi bohaterowie
 * polegli. Do drużyny dołączają nowi: …”. Po zamknięciu znika na dobre.
 * Odświeżane co kilka sekund i po każdej zmianie danych gry (np. ruch w
 * walce), więc pojawia się zaraz po śmierci ostatniego bohatera.
 */
export function PlayerNotices() {
  const player = usePlayer()
  const queryClient = useQueryClient()
  const { data: notices } = useQuery({
    queryKey: NOTICES_KEY,
    enabled: player.isSuccess && !!player.data,
    queryFn: async () => (await GameService.readNotices()).data,
    refetchInterval: 3000,
  })
  const notice = notices?.[0]

  const dismiss = useMutation({
    mutationFn: async (id: number) =>
      GameService.dismissNotice({ path: { notice_id: id } }),
    onSettled: () =>
      queryClient.invalidateQueries({
        predicate: (q) => q.queryKey[0] === "game",
      }),
  })

  useEffect(() => {
    if (!notice) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") dismiss.mutate(notice.id)
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [notice, dismiss])

  if (!notice || (dismiss.isPending && dismiss.variables === notice.id))
    return null
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4">
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="notice-title"
        data-testid="player-notice"
        data-kind={notice.kind}
        className="flex w-full max-w-xl flex-col items-center gap-4 rounded-xl border-4 border-white bg-sadza/95 px-8 py-7 text-center font-gothic text-posciel shadow-[0_0_40px_rgba(255,255,255,0.25)]"
      >
        <h2 id="notice-title" className="text-3xl text-white">
          {notice.title}
        </h2>
        <p data-testid="player-notice-text" className="text-xl">
          {notice.text}
        </p>
        <button
          type="button"
          data-testid="player-notice-close"
          onClick={() => dismiss.mutate(notice.id)}
          className="rounded-sm border border-white bg-ostrzezenie px-6 py-1 text-lg transition-colors hover:bg-swieca"
        >
          Rozumiem
        </button>
      </section>
    </div>
  )
}
