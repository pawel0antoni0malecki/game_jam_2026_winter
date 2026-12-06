import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { toast } from "sonner"

import { ExpeditionService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { usePlayer } from "@/hooks/usePlayer"
import { ARENA_SLOTS } from "@/lib/art"
import { newDungeonState } from "@/lib/dungeon"
import { extractErrorMessage } from "@/utils"
import { useArenaParty } from "./Arena"

/** Aktywna wyprawa gracza z API albo null. */
export function useExpedition() {
  const player = usePlayer()
  return useQuery({
    queryKey: ["game", "expedition", player.data?.id],
    enabled: player.isSuccess,
    queryFn: async () => {
      // brak wyprawy: API zwraca null, który klient podaje jako pusty obiekt
      const data = (await ExpeditionService.readExpedition()).data
      return data && "level" in data ? data : null
    },
  })
}

// miejsce pod polami wyprawy (te same pola co na arenie)
const [left, top, right] = [
  ARENA_SLOTS[0][0],
  ARENA_SLOTS[0][3] + 2,
  ARENA_SLOTS[ARENA_SLOTS.length - 1][2],
]

/**
 * Pod polami wyprawy: czerwony napis „Wyrusz”, który rozpoczyna wyprawę
 * z bohaterami z pól. W trakcie wyprawy zamiast niego: poziom wyprawy
 * i „Zawróć” (porzucenie wyprawy), bo aktywna wyprawa blokuje przenoszenie
 * bohaterów i artefaktów.
 */
export function ExpeditionControls() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { showErrorToast } = useCustomToast()
  const { data: slots } = useArenaParty()
  const { data: expedition, isSuccess } = useExpedition()
  const party = slots?.filter((h) => h !== null) ?? []

  // po starcie i końcu: wyprawa, listy (karczma, poziomy), gracz (złoto), artefakty
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["game"] })

  const start = useMutation({
    // nowa mapa lochu w stanie wyprawy (zapisana na serwerze)
    mutationFn: async () =>
      (
        await ExpeditionService.start({
          body: { state: { ...newDungeonState() } },
        })
      ).data,
    onSuccess: (data) => {
      toast(`Drużyna wyrusza na wyprawę (poziom ${data.expedition_level})`)
      navigate({ to: "/dungeon" })
    },
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: refresh,
  })
  const retreat = useMutation({
    mutationFn: async () =>
      (await ExpeditionService.finish({ body: { success: false } })).data,
    onSuccess: () => toast("Drużyna zawróciła z wyprawy"),
    onError: (error) => showErrorToast(extractErrorMessage(error)),
    onSettled: refresh,
  })

  const go = () => {
    if (party.length === 0) {
      toast.error("Umieść na polach wyprawy co najmniej jednego bohatera")
      return
    }
    start.mutate()
  }

  if (!isSuccess) return null
  return (
    <div
      className="absolute flex flex-col items-center gap-2"
      style={{ left: `${left}%`, top: `${top}%`, width: `${right - left}%` }}
    >
      {expedition ? (
        <>
          <p
            data-testid="expedition-status"
            className="pointer-events-auto font-gothic text-2xl text-swieca [text-shadow:0_2px_4px_rgba(11,11,13,1)]"
          >
            Wyprawa w toku · poziom {expedition.level}
          </p>
          <Link
            to="/dungeon"
            data-testid="dungeon-link"
            className="pointer-events-auto font-gothic text-4xl tracking-widest text-[#c8231f] uppercase [text-shadow:0_0_18px_rgba(158,27,30,0.9),0_2px_4px_rgba(11,11,13,1)] hover:text-[#ef3b33]"
          >
            Do lochu
          </Link>
          <button
            type="button"
            data-testid="retreat-button"
            onClick={() => retreat.mutate()}
            disabled={retreat.isPending}
            className="pointer-events-auto rounded-sm border border-popiol bg-sadza/80 px-4 py-1 font-gothic text-lg text-posciel transition-colors hover:bg-popiol disabled:opacity-60"
          >
            Zawróć
          </button>
        </>
      ) : (
        <button
          type="button"
          data-testid="depart-button"
          onClick={go}
          disabled={start.isPending}
          className="pointer-events-auto font-gothic text-5xl tracking-widest text-[#c8231f] uppercase transition-[color,transform,text-shadow] [text-shadow:0_0_18px_rgba(158,27,30,0.9),0_2px_4px_rgba(11,11,13,1)] hover:scale-110 hover:text-[#ef3b33] disabled:opacity-60"
        >
          Wyrusz
        </button>
      )}
    </div>
  )
}
