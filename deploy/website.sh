#!/usr/bin/env bash
# Build and publish the MA Medics website on the production server.
# Releases are immutable folders; "current" is switched atomically, so a
# failed build never affects the live site. Usage: deploy/website.sh [git-sha]
#
# Runs in two ways:
# - from the GitHub runner after a push (a git checkout): also refreshes the
#   source copy in /srv/mamedics/site-src and installs the website services;
# - from mamedics-website-rebuild.service (that source copy, no git) when the
#   website admin panel changes the product catalogue.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WEB_ROOT="${WEB_ROOT:-/var/www/mamedics}"
SITE_SRC="${SITE_SRC:-/srv/mamedics/site-src}"
export CATALOG_DIR="${CATALOG_DIR:-/var/lib/mamedics-catalog}"
SHA="${1:-$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || cat "$ROOT/.sha" 2>/dev/null || echo manual)}"
KEEP="${KEEP_RELEASES:-5}"

# One build at a time (a push and a catalogue change can arrive together)
exec 9>"$WEB_ROOT/.deploy.lock"
flock -w 600 9

RELEASE="$WEB_ROOT/releases/$(date +%Y%m%d%H%M%S)-$SHA"
PREVIOUS="$(readlink -f "$WEB_ROOT/current" 2>/dev/null || true)"

echo "Building website $SHA (catalogue: $CATALOG_DIR)"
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

if [ "$ROOT" != "$SITE_SRC" ] && [ -d "$SITE_SRC" ]; then
  # Source copy for catalogue rebuilds, with the commit dates recorded by this build
  rsync -a --delete --exclude dist --exclude __pycache__ --exclude .catalog "$ROOT/website/" "$SITE_SRC/website/"
  mkdir -p "$SITE_SRC/deploy"
  install -m 755 "$ROOT/deploy/website.sh" "$SITE_SRC/deploy/website.sh"
  echo "$SHA" > "$SITE_SRC/.sha"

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

  # Website admin panel (website/admin + website/catalog.py): install and restart when changed
  ADMIN_DST="${ADMIN_DIR:-/srv/mamedics/catalog-admin}"
  if [ -d "$ADMIN_DST" ]; then
    STAGE="$(mktemp -d)"
    mkdir -p "$STAGE/static"
    cp "$ROOT/website/admin/catalog_admin.py" "$ROOT/website/catalog.py" "$ROOT/website/blog.py" "$STAGE/"
    cp -R "$ROOT/website/posts" "$STAGE/"
    cp "$ROOT/website/admin/static/"* "$STAGE/static/"
    chmod -R u=rwX,go=rX "$STAGE"  # mktemp -d is private; the service user must read the code
    if ! diff -rq "$STAGE" "$ADMIN_DST" >/dev/null 2>&1; then
      python3 -m py_compile "$STAGE/catalog_admin.py" "$STAGE/catalog.py" "$STAGE/blog.py"
      rsync -a --delete --exclude __pycache__ "$STAGE/" "$ADMIN_DST/"
      sudo -n /usr/bin/systemctl restart mamedics-catalog-admin
      for _ in 1 2 3 4 5 6 7 8 9 10; do
        curl -fsS http://127.0.0.1:8092/admin/api/health >/dev/null 2>&1 && break
        sleep 1
      done
      curl -fsS http://127.0.0.1:8092/admin/api/health >/dev/null || { echo "Website admin failed to start"; exit 1; }
      echo "Website admin updated and restarted"
    fi
    rm -rf "$STAGE"
  fi
fi

# Smoke test through nginx on the server itself
code=$(curl -s -o /dev/null -w '%{http_code}' --resolve mamedics.com:443:127.0.0.1 https://mamedics.com/ || true)
[ "$code" = "200" ] || { echo "Smoke test failed: HTTP $code"; exit 1; }
echo "Website deployed (HTTP $code)"

# IndexNow: tell Bing, Yandex and other IndexNow engines (Bing also feeds ChatGPT and
# Copilot search) which pages are new or changed since the previous release.
# Best effort, never fails the deploy.
KEY=$(python3 -c 'import json;print(json.load(open("site.json")).get("indexNowKey",""))')
if [ -n "$KEY" ] && [ -f "$WEB_ROOT/current/$KEY.txt" ]; then
  BODY="$(mktemp)"
  python3 - "$KEY" "$WEB_ROOT/current/sitemap.xml" "${PREVIOUS:+$PREVIOUS/sitemap.xml}" > "$BODY" <<'PY' || true
import json, os, re, sys
key, new = sys.argv[1], sys.argv[2]
old = sys.argv[3] if len(sys.argv) > 3 else ""
def entries(path):
    text = open(path, encoding="utf-8").read() if path and os.path.exists(path) else ""
    return dict(re.findall(r"<loc>(.*?)</loc>\s*<lastmod>(.*?)</lastmod>", text))
now, before = entries(new), entries(old)
urls = sorted(u for u, m in now.items() if before.get(u) != m) + sorted(set(before) - set(now))
if urls:
    print(json.dumps({"host": "mamedics.com", "key": key,
                      "keyLocation": f"https://mamedics.com/{key}.txt", "urlList": urls[:10000]}))
PY
  if [ -s "$BODY" ]; then
    status=$(curl -s -o /dev/null -w '%{http_code}' -m 20 -H 'Content-Type: application/json; charset=utf-8' \
      --data @"$BODY" https://api.indexnow.org/indexnow || true)
    echo "IndexNow: $(python3 -c 'import json,sys;print(len(json.load(open(sys.argv[1]))["urlList"]))' "$BODY") changed URLs submitted (HTTP $status)"
  else
    echo "IndexNow: no changed URLs"
  fi
  rm -f "$BODY"
fi
