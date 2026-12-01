#!/usr/bin/env bash
# Agilerto installer for Linux (Raspberry Pi OS, Debian, Ubuntu). Safe to run again: it also works as the updater.
#
#   sudo ./deploy/install.sh                       # install or update from this folder
#   sudo ./deploy/install.sh --model qwen2.5:3b    # choose the AI model
#   sudo ./deploy/install.sh --port 80
#   sudo ./deploy/install.sh --install-ollama      # also download Ollama (needs internet)
#   sudo ./deploy/install.sh --skip-ai --skip-refresh   # fully offline install, no AI download, no data fetch
#
# Run it from a release folder made by deploy/build_release.sh, or from the project folder itself.
# Installs to /opt/agilerto (code), /var/lib/agilerto (database, map tiles), /etc/agilerto (settings).
set -euo pipefail

APP_USER=agilerto
APP_DIR=/opt/agilerto
DATA_DIR=/var/lib/agilerto
ETC_DIR=/etc/agilerto
ENV_FILE="$ETC_DIR/agilerto.env"
SERVICE=agilerto

MODEL="" PORT="" SKIP_AI=0 SKIP_REFRESH=0 INSTALL_OLLAMA=0

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mWARN:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

usage() { sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0; }

while [ $# -gt 0 ]; do
  case "$1" in
    --model)          MODEL="${2:?--model needs a value}"; shift 2 ;;
    --port)           PORT="${2:?--port needs a value}"; shift 2 ;;
    --skip-ai)        SKIP_AI=1; shift ;;
    --skip-refresh)   SKIP_REFRESH=1; shift ;;
    --install-ollama) INSTALL_OLLAMA=1; shift ;;
    -h|--help)        usage ;;
    *) die "Unknown option: $1 (try --help)" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "Run this with sudo."
command -v systemctl >/dev/null || die "systemd was not found. See docs/DEPLOYMENT.md for running without it."

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"     # folder that holds backend/, frontend/, deploy/
[ -d "$SRC/backend/app" ] || die "Cannot find backend/app next to deploy/. Run this from a release folder or the project folder."

online() {   # is the internet reachable? (a plain TCP connect, like the app's own check)
  python3 - <<'PY' 2>/dev/null
import socket, sys
try:
    socket.create_connection(("api.open-meteo.com", 443), timeout=3).close()
except OSError:
    sys.exit(1)
PY
}

# ---------------------------------------------------------------- 1. Python
say "Checking Python"
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || die "Python 3.11 or newer is required. On Raspberry Pi OS Bookworm / Ubuntu 24.04: sudo apt install python3 python3-venv"
"$PY" - <<'PY' || die "This Python's sqlite3 has no FTS5 search. Install a Python build with FTS5 (the standard Debian/Ubuntu/Raspberry Pi OS packages have it)."
import sqlite3
sqlite3.connect(":memory:").execute("CREATE VIRTUAL TABLE t USING fts5(x)")
PY
echo "    using $($PY --version)"

# ---------------------------------------------------------------- 2. Frontend must be built
if [ ! -f "$SRC/frontend/dist/index.html" ]; then
  if command -v npm >/dev/null; then
    say "Building the frontend (no frontend/dist found)"
    (cd "$SRC/frontend" && npm ci && npm run build)
  else
    die "No built frontend (frontend/dist). On a computer with Node.js run deploy/build_release.sh, then install from the release it makes."
  fi
fi

# ---------------------------------------------------------------- 3. User and folders
say "Creating the service user and folders"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --home-dir "$DATA_DIR" --shell /usr/sbin/nologin "$APP_USER"
install -d -m 755 "$APP_DIR" "$ETC_DIR"
install -d -o "$APP_USER" -g "$APP_USER" -m 750 "$DATA_DIR" "$DATA_DIR/tiles"

# ---------------------------------------------------------------- 4. Copy the program
if [ "$(realpath "$SRC")" != "$(realpath "$APP_DIR")" ]; then
  say "Copying the program to $APP_DIR"
  rm -rf "$APP_DIR/backend" "$APP_DIR/frontend" "$APP_DIR/deploy" "$APP_DIR/docs"
  install -d "$APP_DIR/backend" "$APP_DIR/frontend" "$APP_DIR/deploy"
  tar -C "$SRC/backend" \
      --exclude='.venv' --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' \
      --exclude='data/disaster.db*' --exclude='data/tiles/*.pmtiles*' --exclude='eval_results.csv' \
      -cf - . | tar -C "$APP_DIR/backend" -xf -
  cp -a "$SRC/frontend/dist" "$APP_DIR/frontend/dist"
  cp -a "$SRC/deploy/." "$APP_DIR/deploy/"
  if [ -d "$SRC/docs" ]; then cp -a "$SRC/docs" "$APP_DIR/docs"; fi
  if [ -f "$SRC/VERSION" ]; then cp -a "$SRC/VERSION" "$APP_DIR/VERSION"; fi
fi
mkdir -p "$APP_DIR/backend/data/tiles"        # the code looks here only when TILES_DIR is not set

# ---------------------------------------------------------------- 5. Python packages
say "Installing Python packages"
if [ ! -x "$APP_DIR/venv/bin/python" ]; then
  "$PY" -m venv "$APP_DIR/venv" 2>/dev/null || {
    command -v apt-get >/dev/null || die "Could not create a virtual environment. Install the python3-venv package."
    warn "python3-venv is missing; installing it with apt (needs internet)"
    apt-get install -y python3-venv
    rm -rf "$APP_DIR/venv"; "$PY" -m venv "$APP_DIR/venv"
  }
fi
PIP=("$APP_DIR/venv/bin/python" -m pip install --disable-pip-version-check -q)
REQ_LOCK="$APP_DIR/backend/requirements.lock.txt"; REQ="$APP_DIR/backend/requirements.txt"
[ -f "$REQ_LOCK" ] || REQ_LOCK="$REQ"
if compgen -G "$SRC/wheels/*.whl" >/dev/null; then
  echo "    using the bundled packages in wheels/ (no internet needed)"
  "${PIP[@]}" --no-index --find-links "$SRC/wheels" -r "$REQ_LOCK" \
    || die "The bundled wheels do not fit this computer (Python version or CPU type differs from the build computer). Rebuild with --wheels on a matching device."
else
  "${PIP[@]}" -r "$REQ_LOCK" || { warn "Pinned versions failed; trying requirements.txt"; "${PIP[@]}" -r "$REQ" \
    || die "pip could not install the packages. Is the internet on? Or build a release with --wheels for offline installs."; }
fi
"$APP_DIR/venv/bin/python" -m compileall -q "$APP_DIR/backend/app" || true

# ---------------------------------------------------------------- 6. Settings file
say "Settings"
if [ ! -f "$ENV_FILE" ]; then
  install -m 640 -o root -g "$APP_USER" "$APP_DIR/deploy/agilerto.env.example" "$ENV_FILE"
  echo "    created $ENV_FILE"
else
  echo "    keeping your existing $ENV_FILE"
fi
set_env() {   # set_env KEY VALUE : replace or append a line in the settings file
  if grep -q "^$1=" "$ENV_FILE"; then sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"; else echo "$1=$2" >> "$ENV_FILE"; fi
}
if [ -n "$MODEL" ]; then set_env OLLAMA_MODEL "$MODEL"; fi
if [ -n "$PORT" ]; then set_env PORT "$PORT"; fi
get_env() { { grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*$//'; } || true; }

run_app() {   # run a command as the service user, with the same settings the service uses, inside backend/
  runuser -u "$APP_USER" -- bash -c "set -a; . '$ENV_FILE'; set +a; cd '$APP_DIR/backend'; $*"
}

# ---------------------------------------------------------------- 7. Map tiles
say "Offline map tiles"
TILE_DST="$(get_env TILES_DIR)"; TILE_DST="${TILE_DST:-$DATA_DIR/tiles}"
install -d -o "$APP_USER" -g "$APP_USER" -m 750 "$TILE_DST"
copied=0
for f in "$SRC"/tiles/*.pmtiles "$SRC"/backend/data/tiles/*.pmtiles; do
  [ -f "$f" ] || continue
  if [ ! -f "$TILE_DST/$(basename "$f")" ] || [ "$f" -nt "$TILE_DST/$(basename "$f")" ]; then
    echo "    copying $(basename "$f") ($(du -h "$f" | cut -f1))"
    install -m 644 -o "$APP_USER" -g "$APP_USER" "$f" "$TILE_DST/$(basename "$f")"
  fi
  copied=1
done
if [ "$copied" -eq 0 ] && ! compgen -G "$TILE_DST/*.pmtiles" >/dev/null; then
  warn "No .pmtiles map file found. The map background will be blank offline."
  warn "Make one on any computer with internet:  python get_tiles.py   then put it in $TILE_DST/"
fi

# ---------------------------------------------------------------- 8. Database
say "Loading the saved data (facilities, hotlines, safety guides)"
run_app "'$APP_DIR/venv/bin/python' seed.py"

if [ "$SKIP_REFRESH" -eq 0 ]; then
  if online; then
    say "Internet found: fetching weather, earthquakes, advisories, news (first refresh)"
    run_app "'$APP_DIR/venv/bin/python' refresh.py --force" || warn "Some sources failed. See the FAILING lines above; the app still works with saved data."
  else
    warn "No internet: skipping the first data refresh. Weather and quakes will show 'no data' until the device goes online once."
  fi
fi

# ---------------------------------------------------------------- 9. Local AI (Ollama)
if [ "$SKIP_AI" -eq 0 ]; then
  say "Local AI"
  if ! command -v ollama >/dev/null; then
    if [ "$INSTALL_OLLAMA" -eq 1 ] && online; then
      command -v curl >/dev/null || apt-get install -y curl
      curl -fsSL https://ollama.com/install.sh | sh
    else
      warn "Ollama is not installed. Install it from https://ollama.com/download (or re-run with --install-ollama while online)."
      warn "Without it the chat shows saved records instead of written answers."
    fi
  fi
  if command -v ollama >/dev/null; then
    systemctl enable --now ollama >/dev/null 2>&1 || true
    AI_MODEL="$(get_env OLLAMA_MODEL)"; AI_MODEL="${AI_MODEL:-llama3.2:3b}"
    sleep 2
    if ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep -qx "$AI_MODEL"; then
      echo "    model $AI_MODEL is already installed"
    elif online; then
      say "Downloading model $AI_MODEL (about 2 GB for the 3B models)"
      ollama pull "$AI_MODEL" || warn "Model download failed. Run: ollama pull $AI_MODEL"
    else
      warn "Model $AI_MODEL is not installed and there is no internet. Copy it from another computer (docs/DEPLOYMENT.md, 'Models without internet')."
    fi
  fi
fi

# ---------------------------------------------------------------- 10. Service
say "Starting the service"
install -m 644 "$APP_DIR/deploy/agilerto.service" "/etc/systemd/system/$SERVICE.service"
systemctl daemon-reload
systemctl enable "$SERVICE" >/dev/null
systemctl restart "$SERVICE"

LISTEN_PORT="$(get_env PORT)"; LISTEN_PORT="${LISTEN_PORT:-8000}"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS -m 2 "http://127.0.0.1:$LISTEN_PORT/api/health" >/dev/null 2>&1 \
     || python3 -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:$LISTEN_PORT/api/health', timeout=2)" 2>/dev/null; then
    ok=1; break
  fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  journalctl -u "$SERVICE" -n 25 --no-pager || true
  die "The service did not answer on port $LISTEN_PORT. See the log above (journalctl -u $SERVICE)."
fi

# ---------------------------------------------------------------- 11. Summary
echo
say "Agilerto is running."
echo "    On this device:   http://localhost:$LISTEN_PORT"
for ip in $(hostname -I 2>/dev/null); do echo "    On the network:   http://$ip:$LISTEN_PORT"; done
echo
python3 - "$LISTEN_PORT" <<'PY' || true
import json, sys, urllib.request
base = f"http://127.0.0.1:{sys.argv[1]}"
def get(p):
    try:
        with urllib.request.urlopen(base + p, timeout=5) as r:
            return json.load(r)
    except Exception:
        return None
ai, tiles, h = get("/api/ai/status"), get("/api/tiles/info"), get("/api/health")
print("    Saved data:       " + (", ".join(f"{k}={v}" for k, v in h["counts"].items()) if h else "unknown"))
print("    Offline map:      " + ("ready" if tiles and tiles.get("usable") else "NOT ready - " + str((tiles or {}).get("reason", "unknown"))))
print("    Local AI:         " + (json.dumps(ai) if ai else "unknown"))
PY
echo
echo "Next: run the offline checks   $APP_DIR/venv/bin/python $APP_DIR/backend/offline_check.py --url http://localhost:$LISTEN_PORT"
echo "Logs:                          journalctl -u $SERVICE -f"
