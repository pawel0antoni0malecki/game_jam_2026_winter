#!/usr/bin/env bash
# Uruchomienie całej gry na serwerze jednym poleceniem (HTTPS z Let's Encrypt).
#
#   bash deploy.sh mojagra.pl admin@mojagra.pl
#
# Pierwsze uruchomienie: instaluje Dockera (gdy go nie ma), tworzy plik
# .env.server z losowymi hasłami i wypisuje hasło administratora. Kolejne
# uruchomienia (np. po `git pull`) używają tych samych haseł: wystarczy
# `bash deploy.sh`. Plik .env (ustawienia deweloperskie) nie jest używany.
#
# Wymagania: domena wskazuje na IP serwera (w Cloudflare szara chmurka),
# porty 80 i 443 otwarte.
set -euo pipefail
cd "$(dirname "$0")"

ENV_FILE=.env.server
say() { printf '\n\033[1;33m== %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mBłąd: %s\033[0m\n' "$*" >&2; exit 1; }

# --- 1. ustawienia (domena, e-mail, hasła) -----------------------------------------
if [[ ! -f $ENV_FILE ]]; then
  DOMAIN=${1:-}
  EMAIL=${2:-}
  [[ -n $DOMAIN && -n $EMAIL ]] ||
    fail "podaj domenę i e-mail administratora: bash deploy.sh mojagra.pl admin@mojagra.pl"
  DOMAIN=${DOMAIN#https://}
  DOMAIN=${DOMAIN#http://}
  DOMAIN=${DOMAIN%/}
  secret() { openssl rand -base64 "$1" | tr -d '/+=\n'; }
  ADMIN_PASSWORD=$(secret 18)
  umask 077
  cat >"$ENV_FILE" <<EOF
DOMAIN=$DOMAIN
PROJECT_NAME="Game Jam 2026"
SECRET_KEY=$(secret 32)
FIRST_SUPERUSER=$EMAIL
FIRST_SUPERUSER_PASSWORD=$ADMIN_PASSWORD
POSTGRES_PASSWORD=$(secret 32)
# e-maile wyłączone (pusty SMTP_HOST); żeby włączyć, uzupełnij:
SMTP_HOST=
SMTP_USER=
SMTP_PASSWORD=
EMAILS_FROM_EMAIL=info@$DOMAIN
EOF
  say "Utworzono $ENV_FILE (hasła zostają na kolejne uruchomienia)"
else
  [[ -z ${1:-} ]] || say "Jest już $ENV_FILE: domena i hasła z pliku (argumenty pominięte)"
fi
# shellcheck disable=SC1090
DOMAIN=$(grep -E '^DOMAIN=' "$ENV_FILE" | cut -d= -f2-)

# --- 2. Docker ---------------------------------------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  say "Instaluję Dockera"
  curl -fsSL https://get.docker.com | sudo sh
fi
DOCKER=(docker)
docker info >/dev/null 2>&1 || DOCKER=(sudo docker)

# mało pamięci (np. t3.micro): plik wymiany, żeby zbudować frontend
mem_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 4096)
if [[ $mem_mb -lt 2500 ]] && ! swapon --show | grep -q .; then
  say "Mało pamięci (${mem_mb} MB): dodaję 2 GB pliku wymiany"
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

# --- 3. budowa i start -------------------------------------------------------------
compose() {
  "${DOCKER[@]}" compose --env-file "$ENV_FILE" -f compose.yml -f compose.deploy.yml "$@"
}
say "Budowanie (za pierwszym razem kilka minut)"
compose build
say "Baza danych: migracje i dane startowe"
compose up -d db
compose run --rm backend bash scripts/prestart.sh
say "Start"
compose up -d --remove-orphans

# --- 4. sprawdzenie ----------------------------------------------------------------
say "Czekam na serwer gry"
for _ in $(seq 1 30); do
  if compose exec -T backend curl -fs http://localhost:8000/api/v1/utils/health-check/ >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

ip=$(curl -fs4 https://checkip.amazonaws.com 2>/dev/null || true)
dns=$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk 'NR==1 {print $1}')
if [[ -n $ip && "$dns" != "$ip" ]]; then
  printf '\n\033[1;31mUwaga: %s wskazuje na "%s", a ten serwer ma IP %s.\033[0m\n' "$DOMAIN" "$dns" "$ip"
  echo "Popraw rekord A w Cloudflare (szara chmurka), potem: bash deploy.sh"
fi

say "Gotowe"
echo "Gra:        https://$DOMAIN"
echo "API (docs): https://$DOMAIN/docs"
if [[ -n ${ADMIN_PASSWORD:-} ]]; then
  echo "Administrator: $(grep -E '^FIRST_SUPERUSER=' "$ENV_FILE" | cut -d= -f2-)"
  echo "Hasło:         $ADMIN_PASSWORD   (zapisz je; jest też w $ENV_FILE)"
fi
echo "Certyfikat HTTPS pobiera się sam w ciągu ~1 minuty. Logi:"
echo "  sudo docker compose --env-file $ENV_FILE -f compose.yml -f compose.deploy.yml logs -f proxy backend"
