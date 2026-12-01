#!/usr/bin/env bash
# Build and deploy the MA Medics ERP on the production server with Docker
# Compose. The image is built from this checkout and tagged with the commit,
# migrations run through the bootstrap service, then web and worker restart.
# Usage: deploy/erp.sh [git-sha]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ERP_ENV_FILE:-/etc/mamedics/erp.env}"
PROJECT="mamedics-erp"
SHA="${1:-$(git -C "$ROOT" rev-parse --short HEAD)}"
IMAGE="mamedics-erp:$SHA"

[ -r "$ENV_FILE" ] || { echo "Missing $ENV_FILE"; exit 1; }

# The ERP image must ship the current stable Chromium (scripts/verify-pdf-browser.mjs
# enforces this). Pin it to today's stable release with checksums of the official
# archives so routine Chrome releases never block a deploy. Results are cached
# per version in $CACHE_DIR.
CACHE_DIR="${CACHE_DIR:-/srv/mamedics/cache}"
sync_pdf_browser() {
  local manifest="$ROOT/erp/scripts/pdf-browser.json" stable cached
  stable=$(curl -fsS --max-time 30 https://googlechromelabs.github.io/chrome-for-testing/last-known-good-versions-with-downloads.json \
    | python3 -c 'import sys,json; print(json.load(sys.stdin)["channels"]["Stable"]["version"])')
  [ -n "$stable" ] || { echo "Could not resolve the stable Chromium version"; return 1; }
  cached="$CACHE_DIR/pdf-browser-$stable.json"
  if [ ! -s "$cached" ]; then
    echo "Pinning PDF browser to Chromium $stable"
    mkdir -p "$CACHE_DIR"
    local tmp; tmp=$(mktemp -d)
    for plat in linux64 linux-arm64; do
      curl -fsSL --max-time 600 -o "$tmp/$plat.zip" \
        "https://storage.googleapis.com/chrome-for-testing-public/$stable/$plat/chrome-$plat.zip"
    done
    python3 - "$stable" "$tmp" > "$cached.new" <<'PY'
import hashlib, json, sys
version, tmp = sys.argv[1], sys.argv[2]
sha = lambda p: hashlib.sha256(open(f"{tmp}/{p}.zip", "rb").read()).hexdigest()
print(json.dumps({"version": version, "archives": {
    "amd64": {"platform": "linux64", "sha256": sha("linux64")},
    "arm64": {"platform": "linux-arm64", "sha256": sha("linux-arm64")}}}, indent=2))
PY
    mv "$cached.new" "$cached"; rm -rf "$tmp"
  fi
  cp "$cached" "$manifest"
}
if docker image inspect "$IMAGE" >/dev/null 2>&1 && [ "${FORCE_BUILD:-0}" != 1 ]; then
  echo "Image $IMAGE already built, reusing it"
else
  sync_pdf_browser
  echo "Building $IMAGE"
  docker build --pull --build-arg OPENBOOKS_VERSION="$SHA" -t "$IMAGE" "$ROOT/erp"
fi

# Point the stack at the new image and force the bootstrap (migrations) to rerun
# (rewritten in place: the deploy user owns the file but not /etc/mamedics)
updated=$(sed -e "s|^OPENBOOKS_IMAGE=.*|OPENBOOKS_IMAGE=$IMAGE|" -e "s|^OPENBOOKS_BOOTSTRAP_REV=.*|OPENBOOKS_BOOTSTRAP_REV=$SHA|" "$ENV_FILE")
printf '%s\n' "$updated" > "$ENV_FILE"

compose() { docker compose -p "$PROJECT" --env-file "$ENV_FILE" -f "$ROOT/erp/compose.yaml" "$@"; }
compose up -d --remove-orphans

# Wait up to 10 minutes for migrations and the web health check
code=000
for _ in $(seq 1 120); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:4780/api/v1/health || true)
  [ "$code" = "200" ] && break
  if [ "$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "$PROJECT-bootstrap-1" 2>/dev/null)" = "exited 1" ]; then
    echo "Bootstrap (migrations) failed:"; compose logs --tail 80 bootstrap; exit 1
  fi
  sleep 5
done
[ "$code" = "200" ] || { echo "Health check failed: HTTP $code"; compose ps; compose logs --tail 80 web; exit 1; }
echo "ERP deployed: $IMAGE (health HTTP $code)"

# Keep the three most recent ERP images for quick rollback
docker images mamedics-erp --format '{{.CreatedAt}}\t{{.Repository}}:{{.Tag}}' | sort -r | tail -n +4 | cut -f2 | xargs -r docker rmi >/dev/null 2>&1 || true
docker image prune -f >/dev/null
