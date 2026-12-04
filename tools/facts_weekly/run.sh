#!/usr/bin/env bash
# The only thing n8n's SSH key can run (authorized_keys: command="<clone>/tools/facts_weekly/run.sh",no-pty,...).
# n8n sends "<verb> <args>"; anything else, or any shell trick, is refused with exit 2. Each verb prints one JSON line.
set -euo pipefail
ROOT="${JSP_FACTS_ROOT:-$HOME/repos/jsp-facts}"
STATE="${JSP_FACTS_STATE:-$HOME/.local/state/jsp-facts}"
ENVFILE="${JSP_FACTS_ENV:-$HOME/.config/jsp-facts/env}"
CMD="${SSH_ORIGINAL_COMMAND:-$*}"
refuse() { printf '{"ok": false, "error": "%s"}\n' "$1"; exit 2; }
case "$CMD" in *[\;\&\|\`\$\(\)\<\>\\\"\'\*\?\!\{\}]*|*$'\n'*) refuse "refused: shell characters";; esac
read -r -a ARGS <<< "$CMD"
case "${ARGS[0]:-}" in
  scan|draft|review|test|push|render|decide|live|pr|ship|close) ;;
  *) refuse "refused: unknown step" ;;
esac
if [ -f "$STATE/PAUSED" ]; then echo '{"ok": true, "paused": true}'; exit 0; fi
if [ -f "$ENVFILE" ]; then set -a; . "$ENVFILE"; set +a; fi
export JSP_FACTS_ROOT="$ROOT" JSP_FACTS_STATE="$STATE"
PY="${JSP_FACTS_PYTHON:-$ROOT/.venv/bin/python}"
cd "$ROOT"
exec "$PY" -m tools.facts_weekly.cli "${ARGS[@]}"
