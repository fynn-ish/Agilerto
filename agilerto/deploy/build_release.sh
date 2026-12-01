#!/usr/bin/env bash
# Build a ready-to-install release folder and .tar.gz. Run this on a computer WITH internet
# (your laptop, Git Bash on Windows, or Linux). The target device then needs no Node.js.
#
#   ./deploy/build_release.sh                 # frontend build + backend + any map tiles you have
#   ./deploy/build_release.sh --wheels        # also bundle Python packages, so the target installs with no internet
#   ./deploy/build_release.sh --no-tiles      # leave the (large) .pmtiles map file out
#   ./deploy/build_release.sh --skip-frontend # reuse the existing frontend/dist
#
# Output: release/agilerto-<version>/  and  release/agilerto-<version>.tar.gz (+ .sha256)
# Note on --wheels: packages are downloaded for THIS computer. The target must have the same operating system,
# CPU type (x86_64 or arm64) and Python minor version. Build on the device type you deploy to (a Raspberry Pi
# builds for a Raspberry Pi), or skip --wheels and let the target download packages while online.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"                       # folder holding backend/ frontend/ deploy/
WITH_TILES=1 WITH_WHEELS=0 SKIP_FRONTEND=0

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --wheels)        WITH_WHEELS=1 ;;
    --no-tiles)      WITH_TILES=0 ;;
    --skip-frontend) SKIP_FRONTEND=1 ;;
    -h|--help)       sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
  shift
done

VERSION="$(git -C "$ROOT" describe --tags --always --dirty 2>/dev/null || true)"
VERSION="${VERSION:-$(date +%Y%m%d)}"
NAME="agilerto-$VERSION"
OUT="$ROOT/release"
STAGE="$OUT/$NAME"

# ---- frontend
if [ "$SKIP_FRONTEND" -eq 0 ]; then
  command -v npm >/dev/null || die "npm not found. Install Node.js 20.19+ or use --skip-frontend with an existing frontend/dist."
  say "Building the frontend"
  ( cd "$ROOT/frontend"
    if [ -f package-lock.json ]; then npm ci; else npm install; fi
    npm run build )
fi
[ -f "$ROOT/frontend/dist/index.html" ] || die "frontend/dist/index.html is missing. Run without --skip-frontend."

# ---- stage
say "Assembling $STAGE"
rm -rf "$STAGE"
mkdir -p "$STAGE/backend" "$STAGE/frontend" "$STAGE/deploy" "$STAGE/docs"

tar -C "$ROOT/backend" \
    --exclude='.venv' --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' \
    --exclude='data/disaster.db*' --exclude='data/tiles/*.pmtiles*' --exclude='eval_results.csv' \
    -cf - . | tar -C "$STAGE/backend" -xf -
cp -a "$ROOT/frontend/dist" "$STAGE/frontend/dist"
cp -a "$ROOT/deploy/." "$STAGE/deploy/"
if [ -d "$ROOT/docs" ]; then cp -a "$ROOT/docs/." "$STAGE/docs/"; fi
printf '%s\n' "$VERSION" > "$STAGE/VERSION"

# ---- optional: map tiles
if [ "$WITH_TILES" -eq 1 ]; then
  mkdir -p "$STAGE/tiles"
  found=0
  for f in "$ROOT"/backend/data/tiles/*.pmtiles; do
    [ -f "$f" ] || continue
    cp -a "$f" "$STAGE/tiles/"; found=1
    say "Including map tiles: $(basename "$f") ($(du -h "$f" | cut -f1))"
  done
  if [ "$found" -eq 0 ]; then
    rmdir "$STAGE/tiles"
    echo "    NOTE: no .pmtiles file in backend/data/tiles/. The release has no offline map." >&2
    echo "          Run  python backend/get_tiles.py  once, then build again." >&2
  fi
fi

# ---- optional: bundled Python packages
if [ "$WITH_WHEELS" -eq 1 ]; then
  say "Downloading Python packages into the release (for offline install on a matching device)"
  PYBIN="$(command -v python3 || command -v python)" || die "Python not found"
  "$PYBIN" -m pip download --disable-pip-version-check -q -r "$ROOT/backend/requirements.lock.txt" -d "$STAGE/wheels" \
    || die "pip download failed. Pinned versions may not exist for this platform; check backend/requirements.lock.txt."
  echo "    $(ls "$STAGE/wheels" | wc -l) files; platform: $("$PYBIN" -c 'import platform,sys; print(platform.machine(), "py%d.%d" % sys.version_info[:2])')"
fi

# ---- archive
say "Creating the archive"
tar -C "$OUT" -czf "$OUT/$NAME.tar.gz" "$NAME"
if command -v sha256sum >/dev/null; then ( cd "$OUT" && sha256sum "$NAME.tar.gz" > "$NAME.tar.gz.sha256" ); fi

echo
echo "Release ready:"
echo "  folder  $STAGE"
echo "  archive $OUT/$NAME.tar.gz ($(du -h "$OUT/$NAME.tar.gz" | cut -f1))"
echo
echo "On the target device:  tar xzf $NAME.tar.gz && cd $NAME && sudo ./deploy/install.sh"
