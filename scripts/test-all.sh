#!/usr/bin/env bash
# Uruchamia wszystkie testy lokalnie: najpierw backend (pytest), potem
# frontend (Playwright w przeglądarce). Uruchamiać z katalogu głównego:
#
#   bash scripts/test-all.sh               # backend + wszystkie testy frontendu
#   bash scripts/test-all.sh login sign-up # backend + tylko wybrane pliki
#
# Wymaga działającego stosu Dockera (docker compose up -d): baza dla
# backendu i API na localhost:8000 dla frontendu. Jeśli testy backendu
# nie przejdą, testy frontendu się nie uruchamiają.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
API="http://localhost:8000/api/v1/utils/health-check/"

step() { printf '\n\033[1;33m=== %s ===\033[0m\n' "$1"; }
fail() { printf '\n\033[1;31m%s\033[0m\n' "$1" >&2; exit 1; }

step "Sprawdzam, czy działa backend w Dockerze"
curl -sf -o /dev/null "$API" \
  || fail "Backend nie odpowiada na $API. Uruchom: docker compose up -d"

step "1/2 Testy backendu (pytest)"
(
  cd "$ROOT/backend"
  FASTAPI_ENV=development uv run pytest tests -p no:warnings -q
) || fail "Testy backendu nie przeszły, pomijam testy frontendu."

step "2/2 Testy frontendu (Playwright)"
(
  cd "$ROOT/frontend"
  # bez Node.js Playwright działa pod Bunem (--bun); przeglądarkę instaluje raz
  bunx --bun playwright install chromium >/dev/null
  bunx --bun playwright test --project=chromium --reporter=line "$@"
) || fail "Testy frontendu nie przeszły (raport: cd frontend && bunx playwright show-report)."

printf '\n\033[1;32mWszystkie testy przeszły.\033[0m\n'
