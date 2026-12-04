#!/usr/bin/env bash
# ubuntu, hourly (2026-12-04): bring in an approved planner facts batch, and nothing else.
# If origin/main is ahead and EVERY changed path is in this checkout's own allowed_paths.txt (the list in the running
# copy, so a batch can never widen its own list), back up data/, fast-forward, reinstall and restart the review app.
# Anything else waiting on main: print "refused: <paths>" and change nothing (a normal deploy brings it in).
#   pull_facts.sh <checkout>      env NO_RESTART=1 / NO_INSTALL=1 for tests
set -euo pipefail
DIR="${1:?checkout}"
cd "$DIR"
git fetch -q origin main
AHEAD="$(git rev-list --count HEAD..origin/main)"
[ "$AHEAD" = "0" ] && exit 0
ALLOWED="tools/facts_weekly/allowed_paths.txt"
[ -f "$ALLOWED" ] || { echo "refused: no $ALLOWED in this checkout"; exit 0; }
BAD=()
while IFS= read -r path; do
  ok=0
  while IFS= read -r glob; do
    case "$glob" in ''|'#'*) continue ;; esac
    # shellcheck disable=SC2053
    if [[ "$path" == $glob ]]; then ok=1; break; fi
  done < "$ALLOWED"
  [ "$ok" = 1 ] || BAD+=("$path")
done < <(git diff --no-renames --name-only HEAD origin/main)   # a rename lists both paths
if [ "${#BAD[@]}" -gt 0 ]; then echo "refused: ${BAD[*]}"; exit 0; fi
if [ -d data ]; then   # next to the checkout, never inside it; the newest 10 are kept
  BK="$(dirname "$PWD")/facts-backups"; mkdir -p "$BK"
  tar czf "$BK/$(basename "$PWD")-data-$(date +%F-%H%M).tgz" data
  ls -1t "$BK"/*.tgz | tail -n +11 | while IFS= read -r old; do rm -f "$old"; done
fi
git merge -q --ff-only origin/main
if [ "${NO_INSTALL:-}" != "1" ]; then .venv/bin/pip install -q -e .; fi
if [ "${NO_RESTART:-}" != "1" ]; then systemctl --user restart autoapply-review; fi
echo "pulled $(git rev-parse --short HEAD)"
