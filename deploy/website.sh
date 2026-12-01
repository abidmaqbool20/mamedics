#!/usr/bin/env bash
# Build and publish the MA Medics website on the production server.
# Releases are immutable folders; "current" is switched atomically, so a
# failed build never affects the live site. Usage: deploy/website.sh [git-sha]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WEB_ROOT="${WEB_ROOT:-/var/www/mamedics}"
SHA="${1:-$(git -C "$ROOT" rev-parse --short HEAD)}"
RELEASE="$WEB_ROOT/releases/$(date +%Y%m%d%H%M%S)-$SHA"
KEEP="${KEEP_RELEASES:-5}"

echo "Building website $SHA"
cd "$ROOT/website"
rm -rf dist
python3 build.py

mkdir -p "$WEB_ROOT/releases"
cp -a dist "$RELEASE"
ln -sfn "$RELEASE" "$WEB_ROOT/current.tmp"
mv -T "$WEB_ROOT/current.tmp" "$WEB_ROOT/current"
echo "Live: $RELEASE"

# Prune old releases, keeping the newest $KEEP
ls -1dt "$WEB_ROOT"/releases/*/ | tail -n +"$((KEEP + 1))" | xargs -r rm -rf

# Smoke test through nginx on the server itself
code=$(curl -s -o /dev/null -w '%{http_code}' --resolve mamedics.com:443:127.0.0.1 https://mamedics.com/ || true)
[ "$code" = "200" ] || { echo "Smoke test failed: HTTP $code"; exit 1; }
echo "Website deployed (HTTP $code)"
