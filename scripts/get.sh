#!/usr/bin/env bash
# jobsearchPal in one command (Mac, Linux, or Windows in WSL), with Docker installed and running:
#
#   curl -fsSL https://raw.githubusercontent.com/palStack-io/jobsearchPal/main/scripts/get.sh | bash
#
# It downloads jobsearchPal into ~/jobsearchPal (JSP_DIR to change it), starts the dashboard and the daily scheduler
# with Docker, and opens http://localhost:8787/. Run it again to update. It never deletes or overwrites your files:
# config, resume, applications and logins stay in that folder.
set -euo pipefail

REPO="https://github.com/palStack-io/jobsearchPal.git"
TARBALL="https://github.com/palStack-io/jobsearchPal/archive/refs/heads/main.tar.gz"

say() { printf '%s\n' "$*"; }
stop() { printf 'jobsearchPal: %s\n' "$*" >&2; exit 1; }

main() {
  local dir="${JSP_DIR:-$HOME/jobsearchPal}"
  # The README before 2026-12-02 installed into ~/auto-apply: update that copy rather than start a second one.
  if [ -z "${JSP_DIR:-}" ] && [ ! -e "$dir" ] && [ -f "$HOME/auto-apply/docker-compose.yml" ]; then
    dir="$HOME/auto-apply"
  fi
  local port="${PORT:-8787}"
  local url="http://localhost:${port}/"

  # 1. Docker, running, with compose. Nothing is downloaded until this passes.
  command -v docker >/dev/null 2>&1 ||
    stop "Docker isn't installed. Install Docker Desktop (https://www.docker.com/products/docker-desktop/), open it, then run this again."
  docker info >/dev/null 2>&1 ||
    stop "Docker is installed but not running. Open Docker Desktop (or start the docker service), wait for it to say it's running, then run this again."
  docker compose version >/dev/null 2>&1 ||
    stop "Docker Compose isn't available. Update Docker Desktop, or install the docker-compose-plugin package."

  # 2. The code: a fresh copy, an update of an earlier one, or nothing if the folder holds something else.
  if [ -d "$dir/.git" ]; then
    say "Updating jobsearchPal in $dir"
    git -C "$dir" pull --ff-only --quiet || say "Couldn't update the code (local changes?); starting the copy you have."
  elif [ -f "$dir/docker-compose.yml" ]; then
    say "Using jobsearchPal in $dir"
  elif [ -e "$dir" ] && [ -n "$(ls -A "$dir" 2>/dev/null)" ]; then
    stop "$dir already has other files in it. Set JSP_DIR to another folder, for example: curl ... | JSP_DIR=~/jsp bash"
  elif command -v git >/dev/null 2>&1; then
    say "Downloading jobsearchPal into $dir"
    git clone --depth 1 "$REPO" "$dir"
  else
    say "Downloading jobsearchPal into $dir"
    mkdir -p "$dir"
    curl -fsSL "$TARBALL" | tar -xz -C "$dir" --strip-components 1
  fi
  cd "$dir"

  # 3. The containers run as uid 1000 unless told otherwise, so files in the folder stay yours.
  local uid gid
  uid="$(id -u)"
  gid="$(id -g)"
  if [ "$uid" != 1000 ] && ! grep -qs '^APP_UID=' .env; then
    printf 'APP_UID=%s\nAPP_GID=%s\n' "$uid" "$gid" >> .env
  fi

  # 4. Start it and wait for the dashboard to answer.
  say "Starting jobsearchPal (the first time downloads about 2 GB)"
  docker compose pull --quiet 2>/dev/null || true
  # web first, alone: it makes the shared agent-home volume. Both starting at once on a fresh install raced to fill it
  # and one failed with "file exists".
  docker compose up -d web && docker compose up -d ||
    stop "Docker couldn't start it (the lines above say why). See the Docker section of $dir/docs/setup.md; it also covers \"address pools\". Logs: cd $dir && docker compose logs web"
  # The browser on this computer that Open it ready to send fills the form in (the finish profile). Its own step: if it
  # can't start, jobsearchPal still runs and the job page uses the old Submit until it does.
  # A new install, or one that turned it on; an install that never did isn't made to download and run it.
  local box_ok=1
  if [ ! -f config.yaml ] || grep -Eq '^[[:space:]]+on_server:[[:space:]]*true' config.yaml; then
    docker compose --profile finish up -d finish finish-proxy >/dev/null 2>&1 || box_ok=0
  fi
  local waited=0 limit="${JSP_WAIT:-120}" code=000
  while [ "$waited" -lt "$limit" ]; do
    code="$(curl -s -o /dev/null -w '%{http_code}' "$url" 2>/dev/null || true)"
    [ "$code" != 000 ] && [ -n "$code" ] && break
    sleep 2
    waited=$((waited + 2))
  done

  say ""
  if [ "$code" = 000 ] || [ -z "$code" ]; then
    say "jobsearchPal is starting but the dashboard isn't answering yet. Give it a minute, then open $url"
    say "If it still doesn't load: cd $dir && docker compose logs web"
  else
    say "jobsearchPal is running: $url"
  fi
  say "Create your account there; six short welcome steps do the rest (your resume, the roles you want, your AI)."
  say "Update later by running the same command again. Stop it with: cd $dir && docker compose down"
  if [ "$box_ok" = 0 ]; then
    say "Note: the browser for Open it ready to send didn't start. Everything else works; try again later with:"
    say "  cd $dir && docker compose --profile finish up -d"
  fi

  if [ -z "${JSP_NO_OPEN:-}" ] && [ "$code" != 000 ]; then
    if [ "$(uname)" = Darwin ]; then open "$url" >/dev/null 2>&1 || true
    elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$url" >/dev/null 2>&1 || true
    fi
  fi
}

main "$@"
