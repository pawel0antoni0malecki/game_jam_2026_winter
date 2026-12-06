import { adminHeaders, adminPlayerId, saveState } from "./utils/cleanup"

/**
 * Przed testami przeglądarki zapamiętuje stan, który testy mogą zmienić,
 * żeby global-teardown.ts cofnął tylko to, co utworzyły testy.
 */
export default async function globalSetup() {
  const headers = await adminHeaders()
  saveState({ adminHadPlayer: (await adminPlayerId(headers)) !== null })
}
