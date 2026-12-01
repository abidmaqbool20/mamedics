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

# Enquiry service (website/api): install and restart only when the code changed
API_SRC="$ROOT/website/api/enquiry_service.py"
API_DST="${ENQUIRY_DIR:-/srv/mamedics/enquiry}/enquiry_service.py"
if [ -f "$API_SRC" ] && ! cmp -s "$API_SRC" "$API_DST"; then
  python3 -m py_compile "$API_SRC"
  install -m 644 "$API_SRC" "$API_DST"
  sudo -n /usr/bin/systemctl restart mamedics-enquiry
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    curl -fsS http://127.0.0.1:8091/api/enquiry/health >/dev/null 2>&1 && break
    sleep 1
  done
  curl -fsS http://127.0.0.1:8091/api/enquiry/health >/dev/null || { echo "Enquiry service failed to start"; exit 1; }
  echo "Enquiry service updated and restarted"
fi

# Smoke test through nginx on the server itself
code=$(curl -s -o /dev/null -w '%{http_code}' --resolve mamedics.com:443:127.0.0.1 https://mamedics.com/ || true)
[ "$code" = "200" ] || { echo "Smoke test failed: HTTP $code"; exit 1; }
echo "Website deployed (HTTP $code)"
