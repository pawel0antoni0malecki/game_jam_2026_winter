import { API, adminHeaders, adminPlayerId, loadState } from "./utils/cleanup"

/**
 * Sprzątanie po testach przeglądarki: usuwa wszystkie konta testowe
 * (adresy z randomEmail(): test_...@example.com). Razem z kontem baza usuwa
 * jego dane: gracza, postacie, artefakty, ekwipunek, statystyki i przedmioty.
 * Usuwa też konta, które zostały po wcześniejszym, przerwanym uruchomieniu.
 *
 * Do tego profil gry administratora, jeśli założyły go testy (przy
 * logowaniu): gdy administrator nie miał go przed testami, zostaje usunięty.
 */
const TEST_ACCOUNT = /^test_[a-z0-9]+@example\.com$/
const PAGE = 100
const PARALLEL = 10

export default async function globalTeardown() {
  const headers = await adminHeaders()

  // najpierw cała lista, potem usuwanie (żeby nie gubić stron listy)
  const ids: string[] = []
  for (let skip = 0; ; skip += PAGE) {
    const r = await fetch(`${API}/users/?skip=${skip}&limit=${PAGE}`, {
      headers,
    })
    if (!r.ok) throw new Error(`Sprzątanie: lista kont ${r.status}`)
    const { data } = (await r.json()) as {
      data: { id: string; email: string }[]
    }
    ids.push(...data.filter((u) => TEST_ACCOUNT.test(u.email)).map((u) => u.id))
    if (data.length < PAGE) break
  }

  for (let i = 0; i < ids.length; i += PARALLEL) {
    await Promise.all(
      ids.slice(i, i + PARALLEL).map(async (id) => {
        const r = await fetch(`${API}/users/${id}`, {
          method: "DELETE",
          headers,
        })
        // 404: konto usunął już sam test
        if (!r.ok && r.status !== 404) {
          throw new Error(`Sprzątanie: usuwanie ${id} ${r.status}`)
        }
      }),
    )
  }
  console.log(`Sprzątanie: usunięto ${ids.length} kont testowych z danymi`)

  const before = loadState()
  const playerId = await adminPlayerId(headers)
  if (before && !before.adminHadPlayer && playerId !== null) {
    const r = await fetch(
      `${API}/admin/game/players/${playerId}?confirm=true`,
      {
        method: "DELETE",
        headers,
      },
    )
    if (!r.ok) throw new Error(`Sprzątanie: profil administratora ${r.status}`)
    console.log("Sprzątanie: usunięto profil gry administratora z testów")
  }
}
