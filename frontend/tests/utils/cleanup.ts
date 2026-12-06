import fs from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"

import { firstSuperuser, firstSuperuserPassword } from "../config.ts"

// Wspólne dla global-setup.ts i global-teardown.ts.
export const API = `${process.env.VITE_API_URL}/api/v1`

// stan sprzed testów (folder ignorowany przez gita, jak zapisane logowanie)
const STATE_FILE = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../playwright/.auth/cleanup.json",
)

export interface StateBefore {
  // czy administrator miał profil gry, zanim testy się zalogowały
  adminHadPlayer: boolean
}

export const saveState = (state: StateBefore) => {
  fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true })
  fs.writeFileSync(STATE_FILE, JSON.stringify(state))
}

/** Stan sprzed testów albo null, gdy setup się nie wykonał. */
export const loadState = (): StateBefore | null =>
  fs.existsSync(STATE_FILE)
    ? (JSON.parse(fs.readFileSync(STATE_FILE, "utf8")) as StateBefore)
    : null

/** Nagłówki z tokenem administratora. */
export async function adminHeaders() {
  const login = await fetch(`${API}/login/access-token`, {
    method: "POST",
    body: new URLSearchParams({
      username: firstSuperuser,
      password: firstSuperuserPassword,
    }),
  })
  if (!login.ok) throw new Error(`Logowanie administratora: ${login.status}`)
  return { Authorization: `Bearer ${(await login.json()).access_token}` }
}

/** Profil gry administratora (id) albo null. */
export async function adminPlayerId(
  headers: Record<string, string>,
): Promise<number | null> {
  const r = await fetch(`${API}/game/player`, { headers })
  if (r.status === 404) return null
  if (!r.ok) throw new Error(`Profil gry administratora: ${r.status}`)
  return (await r.json()).id
}
