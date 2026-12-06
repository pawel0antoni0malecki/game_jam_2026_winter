import { useQuery } from "@tanstack/react-query"
import { AxiosError } from "axios"

import { GameService, type PlayerPublic, UsersService } from "@/client"
import { playIntro } from "@/lib/voice"
import { showWelcome } from "@/lib/welcome"

// takie same zasady jak w backendzie (config.NICK_MAX_LENGTH)
const NICK_MAX_LENGTH = 32
const DEFAULT_AVATAR = 1

const statusOf = (error: unknown) =>
  error instanceof AxiosError ? error.response?.status : undefined

/** Nick z imienia z rejestracji, a bez imienia z początku adresu e-mail. */
export function defaultNick(
  fullName: string | null | undefined,
  email: string,
) {
  const nick = (fullName?.trim() || email.split("@")[0]).trim()
  return nick.slice(0, NICK_MAX_LENGTH) || "Gracz"
}

/**
 * Profil gry zalogowanego użytkownika. Gdy go nie ma (pierwsze logowanie),
 * zakłada go automatycznie: nick z imienia albo e-maila, awatar 1. Przy
 * zakładaniu profilu serwer daje artefakt miesiąca urodzenia (pole 1/1),
 * a gracz słyszy wprowadzenie (sounds/wprowadzenie.mp3).
 */
async function readOrCreatePlayer(): Promise<PlayerPublic> {
  try {
    return (await GameService.readPlayer()).data
  } catch (error) {
    if (statusOf(error) !== 404) throw error
  }
  const me = (await UsersService.readUserMe()).data
  try {
    const player = (
      await GameService.createPlayer({
        body: {
          nick: defaultNick(me.full_name, me.email),
          avatar: DEFAULT_AVATAR,
        },
      })
    ).data
    // pierwsze logowanie do gry: głos z wprowadzeniem
    playIntro()
    showWelcome()
    return player
  } catch (error) {
    // drugi kartą założył profil w tej samej chwili: wystarczy go odczytać
    if (statusOf(error) !== 409) throw error
    return (await GameService.readPlayer()).data
  }
}

export const PLAYER_QUERY_KEY = ["game", "player"]

export function usePlayer() {
  return useQuery({
    queryKey: PLAYER_QUERY_KEY,
    queryFn: readOrCreatePlayer,
    retry: false,
    // złoto może się zmienić poza tą kartą (np. administrator, druga karta):
    // po 10 s dane są nieświeże i wczytują się przy powrocie do okna
    staleTime: 10_000,
  })
}
