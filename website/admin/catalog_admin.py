#!/usr/bin/env python3
"""MA Medics website admin panel: stock and blog posts.

Serves the admin panel at /admin/ (nginx proxies https://mamedics.com/admin/ to
127.0.0.1:8092) and a JSON API under /admin/api/. Products are stored in
CATALOG_DIR/products.json and their media in CATALOG_DIR/media/products/.

Every change bumps the catalogue revision and creates CATALOG_DIR/rebuild.request.
On the server a systemd path unit (mamedics-website-rebuild.path) sees that file
and rebuilds the static website, so new and edited products go live within a
minute, with their pages, structured data, sitemap entries and listing cards.

Usage:
    catalog_admin.py serve                    run the service
    catalog_admin.py set-password <username>  create a user or change a password (reads stdin)
    catalog_admin.py remove-user <username>

Standard library plus Pillow (python3-pil) for picture processing.
"""
import datetime
import getpass
import hashlib
import hmac
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
# catalog.py is installed next to this file on the server and lives one level up in the repository.
for candidate in (HERE, HERE.parent):
    if (candidate / "catalog.py").is_file():
        sys.path.insert(0, str(candidate))
        break
import blog  # noqa: E402
import catalog  # noqa: E402

# Repository checkout: website/.catalog. Installed copy on the server: /var/lib/mamedics-catalog.
CATALOG_DIR = Path(os.environ.get("CATALOG_DIR") or (HERE.parent / ".catalog" if (HERE.parent / "build.py").is_file()
                                                     else "/var/lib/mamedics-catalog"))
MEDIA_DIR = CATALOG_DIR / "media" / "products"
STORE = CATALOG_DIR / "products.json"
USERS = CATALOG_DIR / "users.json"
REQUEST = CATALOG_DIR / "rebuild.request"
STATIC = HERE / "static"
LISTEN = os.environ.get("CATALOG_LISTEN", "127.0.0.1:8092")
LIVE_REVISION = Path(os.environ.get("CATALOG_LIVE_REVISION") or HERE.parent / "dist" / ".catalog-revision")
SITE_URL = os.environ.get("CATALOG_SITE_URL", "").rstrip("/")  # empty: same origin as the admin
ORIGIN = os.environ.get("CATALOG_ORIGIN", "https://mamedics.com")
SECURE_COOKIE = os.environ.get("CATALOG_SECURE_COOKIE", "1") != "0"
REBUILD_CMD = os.environ.get("CATALOG_REBUILD_CMD", "")  # local development: run the build directly
COOKIE = "__Host-ma_admin" if SECURE_COOKIE else "ma_admin"

MAX_JSON = 512 * 1024
MAX_IMAGE = 25 * 1024 * 1024
MAX_VIDEO = 95 * 1024 * 1024  # Cloudflare accepts uploads up to 100 MB
MAX_IMAGES = 24
MAX_VIDEOS = 8
IMAGE_WIDTHS = (480, 960, 1600)
SESSION_TTL = 12 * 3600
SESSION_IDLE = 4 * 3600
LOGIN_WINDOW = 900
LOGIN_PER_IP = 6
LOGIN_GLOBAL = 60
PKT = datetime.timezone(datetime.timedelta(hours=5))
MEDIA_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,90}\.(webp|jpg|mp4|webm)$")
ID_RE = re.compile(r"^[a-f0-9]{6,16}$")

log = logging.getLogger("catalog-admin")
store_lock = threading.Lock()
sessions = {}
sessions_lock = threading.Lock()
failures = {}
failures_lock = threading.Lock()
rebuild_event = threading.Event()


class ApiError(Exception):
    def __init__(self, status, message, extra=None):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra or {}


def now():
    return datetime.datetime.now(PKT).isoformat(timespec="seconds")


# ---------------------------------------------------------------- store

def load_store():
    return catalog.read_store(CATALOG_DIR)


def save_store(data, publish=True):
    """Write atomically, bump the revision and ask for a website rebuild."""
    data["revision"] = int(data.get("revision", 0)) + 1
    data["updated_at"] = now()
    if publish:
        # The revision the website must reach before the admin shows "live".
        data["publish_revision"] = data["revision"]
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=CATALOG_DIR, prefix=".products-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.chmod(tmp, 0o644)
    os.replace(tmp, STORE)
    if publish:
        REQUEST.write_text(str(data["revision"]), encoding="utf-8")
        rebuild_event.set()
    return data


def find(data, pid):
    for p in data["products"]:
        if p["id"] == pid:
            return p
    raise ApiError(404, "Product not found.")


def summary(p):
    thumb = catalog.image_url(p["images"][0], 480) if p.get("images") else ""
    return {k: p.get(k) for k in ("id", "title", "slug", "status", "category", "condition", "availability", "price",
                                  "compare_price", "show_compare", "featured", "updated_at", "published_at")} | {
        "thumb": thumb, "images": len(p.get("images", [])), "videos": len(p.get("videos", [])),
        "url": f"{SITE_URL}/{catalog.rel_path(p)[:-5]}" if p.get("slug") else "",
        "promo": catalog.promo_active(p)}


def unique_slug(data, slug, pid):
    taken = {p["slug"] for p in data["products"] if p["id"] != pid}
    base, n = slug or "product", 2
    while slug in taken or not slug:
        slug = f"{base}-{n}"
        n += 1
    return slug


def blank_product(title):
    stamp = now()
    return {"id": secrets.token_hex(4), "title": title, "slug": "", "status": "draft", "category": "machine",
            "condition": "new", "availability": "in_stock", "application": "both", "brand": "", "model": "",
            "sku": "", "summary": "", "description": "", "highlights": [], "specs": [], "price": None,
            "compare_price": None, "show_compare": False, "promo_label": "", "promo_ends": None, "price_note": "",
            "warranty": "", "keywords": [], "faqs": [], "images": [], "videos": [], "featured": False,
            "seo_title": "", "seo_description": "", "created_at": stamp, "updated_at": stamp,
            "published_at": None, "ever_published": False}


def apply_edit(data, pid, payload):
    """Validate and store an edit. Returns (product, warnings) or raises 422 with the errors."""
    p = find(data, pid)
    edited, errors, warnings = catalog.normalize(payload, p)
    edited["slug"] = unique_slug(data, edited["slug"], pid) if not p.get("ever_published") else p["slug"]
    for other in data["products"]:
        if other["id"] != pid and other["title"].strip().lower() == edited["title"].strip().lower():
            errors.append("Another product already has this title. Add the model, condition or a detail to make "
                          "it unique (each page needs its own title for Google).")
    if errors:
        raise ApiError(422, errors[0], {"errors": errors, "warnings": warnings})
    stamp = now()
    edited["updated_at"] = stamp
    if edited["status"] == "published":
        edited["ever_published"] = True
        edited["published_at"] = p.get("published_at") or stamp
    p.clear()
    p.update(edited)
    return p, warnings


# ---------------------------------------------------------------- media

def media_stem(p):
    return f"{(p.get('slug') or catalog.slugify(p['title']) or 'product')[:50].rstrip('-')}-{secrets.token_hex(3)}"


def process_image(raw, p, widths=IMAGE_WIDTHS, social=True):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise ApiError(500, "Picture processing is not installed on the server (python3-pil).")
    Image.MAX_IMAGE_PIXELS = 60_000_000
    try:
        im = Image.open(io.BytesIO(raw))
        fmt = im.format
        im.load()
    except Exception:
        raise ApiError(415, "That file is not a picture we can read. Use JPG, PNG or WebP.")
    if fmt not in ("JPEG", "PNG", "WEBP", "MPO", "GIF"):
        raise ApiError(415, "Use a JPG, PNG or WebP picture.")
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P", "PA"):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel("A"))
        im = bg
    else:
        im = im.convert("RGB")
    width, height = im.size
    if width < 300 or height < 300:
        raise ApiError(422, "The picture is too small. Use at least 600 pixels wide for a sharp product page.")
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    stem = media_stem(p)
    files, written = {}, []
    try:
        for target in widths:
            w = min(target, width)
            if str(w) in files:
                break
            h = round(height * w / width)
            out = im if w == width else im.resize((w, h), Image.Resampling.LANCZOS)
            name = f"{stem}-{w}.webp"
            out.save(MEDIA_DIR / name, "WEBP", quality=82, method=4)
            written.append(name)
            files[str(w)] = name
            last = (w, h)
        ow = min(1200, width)
        oh = round(height * ow / width)
        og_name = None
        if social:
            og = im if ow == width else im.resize((ow, oh), Image.Resampling.LANCZOS)
            og_name = f"{stem}-og.jpg"
            og.save(MEDIA_DIR / og_name, "JPEG", quality=85, optimize=True, progressive=True)
            written.append(og_name)
    except Exception:
        remove_files(written)
        log.exception("image processing failed")
        raise ApiError(500, "The picture could not be processed.")
    return {"id": secrets.token_hex(4), "alt": "", "w": last[0], "h": last[1], "files": files, "og": og_name,
            "og_w": ow, "og_h": oh, "added_at": now()}


def remove_files(names):
    for name in names:
        if name and MEDIA_NAME.match(name):
            try:
                (MEDIA_DIR / name).unlink()
            except FileNotFoundError:
                pass


def media_files(p):
    names = []
    for img in p.get("images", []):
        names += list((img.get("files") or {}).values()) + [img.get("og")]
    for v in p.get("videos", []):
        if v.get("kind") == "file":
            names.append(v.get("file"))
        names += poster_files(v)
    return names


def poster_files(v):
    return list((v.get("poster") or {}).get("files", {}).values())


# ---------------------------------------------------------------- auth

def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got.hex(), digest)
    except (ValueError, TypeError):
        return False


DUMMY_HASH = hash_password(secrets.token_hex(8))


def load_users():
    try:
        return json.loads(USERS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def save_users(users):
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=CATALOG_DIR, prefix=".users-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(users, fh, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, USERS)


def login_blocked(ip):
    cutoff = time.monotonic() - LOGIN_WINDOW
    with failures_lock:
        for key in list(failures):
            failures[key] = [t for t in failures[key] if t > cutoff]
            if not failures[key]:
                del failures[key]
        total = sum(len(v) for v in failures.values())
        return len(failures.get(ip, [])) >= LOGIN_PER_IP or total >= LOGIN_GLOBAL


def record_failure(ip):
    with failures_lock:
        failures.setdefault(ip, []).append(time.monotonic())


def new_session(user):
    token = secrets.token_urlsafe(32)
    with sessions_lock:
        sessions[token] = {"user": user, "csrf": secrets.token_urlsafe(24), "created": time.time(),
                           "seen": time.time()}
        return token, sessions[token]


def get_session(token):
    if not token:
        return None
    with sessions_lock:
        s = sessions.get(token)
        if not s:
            return None
        t = time.time()
        if t - s["created"] > SESSION_TTL or t - s["seen"] > SESSION_IDLE:
            sessions.pop(token, None)
            return None
        s["seen"] = t
        return s


# ---------------------------------------------------------------- rebuild

def rebuild_worker():
    """Local development only: run the site build after changes (on the server systemd does this)."""
    while True:
        rebuild_event.wait()
        time.sleep(1.5)  # gather bursts of edits into one build
        rebuild_event.clear()
        try:
            REQUEST.unlink()
        except FileNotFoundError:
            pass
        started = time.monotonic()
        result = subprocess.run(shlex.split(REBUILD_CMD), capture_output=True, text=True)
        log.info("rebuild exited %s in %.1fs %s", result.returncode, time.monotonic() - started,
                 (result.stdout + result.stderr).strip().splitlines()[-1:] or "")


def live_revision():
    try:
        return int(LIVE_REVISION.read_text().strip() or 0)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- HTTP

STATIC_FILES = {"index.html", "admin.js", "admin.css", "favicon.png"}
CSP = ("default-src 'self'; img-src 'self' data: blob: https://i.ytimg.com; media-src 'self' blob:; "
       "style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
       "form-action 'self'; object-src 'none'")


class Handler(BaseHTTPRequestHandler):
    server_version = "MAMedicsAdmin"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        log.info("%s %s", self.client_ip(), fmt % args)

    def client_ip(self):
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return self.headers.get("X-Real-IP") or self.client_address[0]
        return self.client_address[0]

    # -- responses
    def send(self, status, body=b"", ctype="application/json; charset=utf-8", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Robots-Tag", "noindex, nofollow, noarchive")
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, status, data, headers=None):
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), headers=headers)

    # -- request helpers
    def cookie(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE:
                return v
        return None

    def body_length(self, limit):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(411, "Content-Length required.")
        if length <= 0:
            raise ApiError(400, "Empty request.")
        if length > limit:
            self.close_connection = True
            raise ApiError(413, f"File is too large. The limit is {limit // (1024 * 1024)} MB.")
        return length

    def read_json(self):
        raw = self.rfile.read(self.body_length(MAX_JSON))
        try:
            data = json.loads(raw)
        except ValueError:
            raise ApiError(400, "Invalid JSON.")
        if not isinstance(data, dict):
            raise ApiError(400, "Invalid request.")
        return data

    def require_session(self, mutating):
        s = get_session(self.cookie())
        if not s:
            raise ApiError(401, "Please sign in again.")
        if mutating:
            origin = self.headers.get("Origin")
            if origin and origin != ORIGIN:
                raise ApiError(403, "Request from an unexpected origin.")
            if not hmac.compare_digest(self.headers.get("X-CSRF-Token") or "", s["csrf"]):
                raise ApiError(403, "Security token mismatch. Reload the page.")
        return s

    # -- dispatch
    def do_GET(self):
        self.dispatch("GET")

    def do_HEAD(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_PUT(self):
        self.dispatch("PUT")

    def do_DELETE(self):
        self.dispatch("DELETE")

    def dispatch(self, method):
        path = urllib.parse.urlsplit(self.path).path
        try:
            if path in ("/admin", "/admin/index.html"):
                return self.send(301, b"", "text/plain", {"Location": "/admin/"})
            if path == "/admin/":
                return self.static("index.html")
            if path.startswith("/admin/static/"):
                return self.static(path[len("/admin/static/"):])
            if path.startswith("/media/products/") and method == "GET":
                return self.media(path[len("/media/products/"):])
            if path == "/admin/api/health":
                return self.json(200, {"ok": True})
            if path.startswith("/admin/api/"):
                return self.api(method, path[len("/admin/api/"):].strip("/").split("/"))
            raise ApiError(404, "Not found.")
        except ApiError as exc:
            if method != "GET":
                self.close_connection = True  # an unread request body must not leak into the next request
            self.json(exc.status, {"error": exc.message, **exc.extra})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            log.exception("request failed")
            self.json(500, {"error": "Something went wrong on the server."})

    def static(self, name):
        if name not in STATIC_FILES or not (STATIC / name).is_file():
            raise ApiError(404, "Not found.")
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send(200, (STATIC / name).read_bytes(), ctype)

    def media(self, name):
        """Media for local development; on the server nginx serves /media/ directly."""
        if not MEDIA_NAME.match(name) or not (MEDIA_DIR / name).is_file():
            raise ApiError(404, "Not found.")
        ctype = {"webp": "image/webp", "jpg": "image/jpeg", "mp4": "video/mp4", "webm": "video/webm"}[
            name.rsplit(".", 1)[1]]
        self.send(200, (MEDIA_DIR / name).read_bytes(), ctype)

    # -- API
    def api(self, method, parts):
        route = parts[0] if parts else ""
        if route == "login" and method == "POST":
            return self.login()
        if route == "session" and method == "GET":
            s = get_session(self.cookie())
            if not s:
                raise ApiError(401, "Not signed in.")
            return self.json(200, {"user": s["user"], "csrf": s["csrf"], "meta": meta()})
        s = self.require_session(method != "GET")
        if route == "logout" and method == "POST":
            with sessions_lock:
                sessions.pop(self.cookie(), None)
            return self.json(200, {"ok": True}, {"Set-Cookie": self.cookie_header("", 0)})
        if route == "status" and method == "GET":
            data = load_store()
            live = live_revision()
            target = data.get("publish_revision", 0)
            return self.json(200, {"revision": target, "live": live,
                                   "publishing": live is not None and live < target,
                                   "queued": REQUEST.exists()})
        if route == "keywords" and method == "POST":
            return self.json(200, {"keywords": catalog.suggest_keywords(self.read_json())})
        if route == "posts":
            return self.posts(method, parts[1:], s)
        if route == "products":
            return self.products(method, parts[1:], s)
        raise ApiError(404, "Not found.")

    def cookie_header(self, value, max_age):
        attrs = f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
        return attrs + ("; Secure" if SECURE_COOKIE else "")

    def login(self):
        ip = self.client_ip()
        if login_blocked(ip):
            raise ApiError(429, "Too many sign-in attempts. Wait 15 minutes and try again.")
        origin = self.headers.get("Origin")
        if origin and origin != ORIGIN:
            raise ApiError(403, "Request from an unexpected origin.")
        data = self.read_json()
        username = str(data.get("username", "")).strip().lower()[:120]
        password = str(data.get("password", ""))[:200]
        user = load_users().get(username)
        ok = verify_password(password, user["hash"] if user else DUMMY_HASH) and bool(user)
        if not ok:
            record_failure(ip)
            log.warning("failed sign-in for %r from %s", username, ip)
            time.sleep(0.5)
            raise ApiError(401, "Wrong username or password.")
        token, s = new_session(username)
        log.info("signed in: %s from %s", username, ip)
        self.json(200, {"user": username, "csrf": s["csrf"], "meta": meta()},
                  {"Set-Cookie": self.cookie_header(token, SESSION_TTL)})

    def posts(self, method, parts, session):
        pid = parts[0] if parts else None
        if len(parts) > 1:
            raise ApiError(404, "Post not found.")
        if method == "GET":
            posts = blog.all_posts(load_store())
            if not pid:
                return self.json(200, {"posts": [
                    {"id": key, "words": blog.words(p), **{k: v for k, v in p.items() if k != "body"}}
                    for key, p in sorted(posts.items(), key=lambda item: item[1]["updated_at"], reverse=True)]})
            if pid not in posts:
                raise ApiError(404, "Post not found.")
            return self.json(200, {"post": posts[pid]})
        if not ((method == "POST" and not pid) or (method == "PUT" and pid)):
            raise ApiError(405, "Use draft status to withdraw an article.")
        payload = self.read_json()
        with store_lock:
            data = load_store()
            posts = blog.all_posts(data)
            if pid and pid not in posts:
                raise ApiError(404, "Post not found.")
            previous = posts.get(pid, {})
            if previous and previous["updated_at"] != payload.get("updated_at"):
                raise ApiError(409, "This post changed since you opened it. Copy your edits and reload.")
            try:
                post = blog.edit(payload, previous, datetime.datetime.now(PKT).isoformat())
            except ValueError as exc:
                raise ApiError(422, str(exc))
            for key, other in posts.items():
                if key == pid:
                    continue
                for field in ("slug", "title", "seo_title", "description"):
                    if post[field] and post[field].casefold() == other[field].casefold():
                        raise ApiError(422, f"Another post uses that {field.replace('_', ' ')}.")
            pid = pid or secrets.token_hex(8)
            data.setdefault("posts", {})[pid] = post
            publish = "published" in (previous.get("status"), post["status"])
            if publish:
                data["blog_modified"] = post["updated_at"]
            save_store(data, publish=publish)
        log.info("%s saved blog post %s (%s)", session["user"], pid, post["status"])
        return self.json(200, {"id": pid, "post": post})

    def products(self, method, parts, session):
        pid = parts[0] if parts else None
        if pid is not None and not ID_RE.match(pid):
            raise ApiError(404, "Product not found.")
        sub = parts[1] if len(parts) > 1 else None
        item = parts[2] if len(parts) > 2 else None

        if pid is None and method == "GET":
            data = load_store()
            items = sorted(data["products"], key=lambda p: p.get("updated_at") or "", reverse=True)
            return self.json(200, {"products": [summary(p) for p in items], "revision": data.get("revision", 0)})
        if pid is None and method == "POST":
            payload = self.read_json()
            title = catalog.clean_text(payload.get("title"), catalog.LIMITS["title"])
            if len(title) < 3:
                raise ApiError(422, "Add a product title.")
            with store_lock:
                data = load_store()
                if any(p["title"].lower() == title.lower() for p in data["products"]):
                    raise ApiError(422, "Another product already has this title.")
                p = blank_product(title)
                p["category"] = payload.get("category") if payload.get("category") in catalog.CATEGORIES else "machine"
                p["slug"] = unique_slug(data, catalog.slugify(title), p["id"])
                data["products"].append(p)
                save_store(data, publish=False)
            log.info("%s created product %s", session["user"], p["id"])
            return self.json(201, {"product": p})

        if sub in ("images", "videos") and method == "POST" and item is None:
            return self.upload(sub, pid)
        if sub == "videos" and item and len(parts) > 3 and parts[3] == "poster" and method == "POST":
            return self.poster(pid, item)

        with store_lock:
            data = load_store()
            p = find(data, pid)
            if sub is None and method == "GET":
                return self.json(200, {"product": p, "url": summary(p)["url"]})
            if sub is None and method == "PUT":
                payload = self.read_json()
                was_public = p.get("status") == "published"
                p, warnings = apply_edit(data, pid, payload)
                save_store(data, publish=was_public or p["status"] == "published")
                log.info("%s saved product %s (%s)", session["user"], pid, p["status"])
                return self.json(200, {"product": p, "warnings": warnings, "url": summary(p)["url"]})
            if sub is None and method == "DELETE":
                was_public = p.get("status") == "published"
                data["products"].remove(p)
                save_store(data, publish=was_public)
                remove_files(media_files(p))
                log.info("%s deleted product %s", session["user"], pid)
                return self.json(200, {"ok": True})
            if sub == "duplicate" and method == "POST":
                copy = json.loads(json.dumps(p))
                copy.update({"id": secrets.token_hex(4), "status": "draft", "ever_published": False,
                             "published_at": None, "created_at": now(), "updated_at": now(),
                             "images": [], "videos": []})
                n = 2
                while any(x["title"].lower() == f"{p['title']} (copy {n})".lower() for x in data["products"]):
                    n += 1
                copy["title"] = f"{p['title']} (copy {n})" if n > 2 else f"{p['title']} (copy)"
                copy["slug"] = unique_slug(data, catalog.slugify(copy["title"]), copy["id"])
                data["products"].append(copy)
                save_store(data, publish=False)
                return self.json(201, {"product": copy})
            if sub == "images" and method == "DELETE" and item:
                img = next((i for i in p.get("images", []) if i["id"] == item), None)
                if not img:
                    raise ApiError(404, "Picture not found.")
                if p.get("status") == "published" and len(p["images"]) == 1:
                    raise ApiError(422, "A published product needs at least one picture. Upload another first.")
                p["images"].remove(img)
                p["updated_at"] = now()
                save_store(data, publish=p.get("status") == "published")
                remove_files(list(img.get("files", {}).values()) + [img.get("og")])
                return self.json(200, {"ok": True})
            if sub == "videos" and method == "DELETE" and item:
                video = next((v for v in p.get("videos", []) if v["id"] == item), None)
                if not video:
                    raise ApiError(404, "Video not found.")
                p["videos"].remove(video)
                p["updated_at"] = now()
                save_store(data, publish=p.get("status") == "published")
                if video.get("kind") == "file":
                    remove_files([video.get("file")] + poster_files(video))
                return self.json(200, {"ok": True})
        raise ApiError(404, "Not found.")

    def upload(self, kind, pid):
        """Receive a picture, a video file or a YouTube link without holding the store lock."""
        p = find(load_store(), pid)
        limit, count = (MAX_IMAGES, "images") if kind == "images" else (MAX_VIDEOS, "videos")
        if len(p.get(count, [])) >= limit:
            raise ApiError(422, f"A product can have up to {limit} {'pictures' if kind == 'images' else 'videos'}.")
        if kind == "images":
            record = process_image(self.rfile.read(self.body_length(MAX_IMAGE)), p)
            files = list(record["files"].values()) + [record["og"]]
        elif (self.headers.get("Content-Type") or "").startswith("application/json"):
            payload = self.read_json()
            yid = catalog.youtube_id(payload.get("url"))
            if not yid:
                raise ApiError(422, "Paste a YouTube link such as https://www.youtube.com/watch?v=...")
            record = {"id": secrets.token_hex(4), "kind": "youtube", "youtube_id": yid,
                      "title": catalog.clean_text(payload.get("title"), catalog.LIMITS["video_title"]),
                      "added_at": now()}
            files = []
        else:
            record = self.receive_video(p)
            files = [record["file"]]
        with store_lock:
            data = load_store()
            try:
                p = find(data, pid)
            except ApiError:
                remove_files(files)
                raise
            p.setdefault(count, []).append(record)
            p["updated_at"] = now()
            save_store(data, publish=p.get("status") == "published")
        return self.json(201, {"image" if kind == "images" else "video": record})

    def poster(self, pid, vid):
        """Cover frame for an uploaded video, captured in the admin's browser."""
        p = find(load_store(), pid)
        record = process_image(self.rfile.read(self.body_length(MAX_IMAGE)), p, widths=(480, 960), social=False)
        record.pop("og", None)
        new_files = list(record["files"].values())
        with store_lock:
            data = load_store()
            p = find(data, pid)
            video = next((v for v in p.get("videos", []) if v["id"] == vid and v.get("kind") == "file"), None)
            if not video:
                remove_files(new_files)
                raise ApiError(404, "Video not found.")
            old = poster_files(video)
            video["poster"] = record
            p["updated_at"] = now()
            save_store(data, publish=p.get("status") == "published")
        remove_files(old)
        return self.json(201, {"poster": record})

    def receive_video(self, p):
        length = self.body_length(MAX_VIDEO)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=MEDIA_DIR, prefix=".upload-")
        try:
            with os.fdopen(fd, "wb") as fh:
                remaining = length
                head = b""
                while remaining:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        raise ApiError(400, "Upload interrupted.")
                    if len(head) < 16:
                        head += chunk[:16]
                    fh.write(chunk)
                    remaining -= len(chunk)
            if head[4:8] == b"ftyp":
                ext, ctype = "mp4", "video/mp4"
            elif head[:4] == b"\x1a\x45\xdf\xa3":
                ext, ctype = "webm", "video/webm"
            else:
                raise ApiError(415, "Upload an MP4 or WebM video (most phones record MP4).")
            name = f"{media_stem(p)}.{ext}"
            os.chmod(tmp, 0o644)
            os.replace(tmp, MEDIA_DIR / name)
            tmp = None
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)
        return {"id": secrets.token_hex(4), "kind": "file", "file": name, "type": ctype, "size": length,
                "title": "", "added_at": now()}


def meta():
    return {
        "blogTopics": {k: v[0] for k, v in blog.TOPICS.items()}, "blogLimits": blog.LIMITS,
        "categories": {k: v["label"] for k, v in catalog.CATEGORIES.items()},
        "conditions": {k: v["label"] for k, v in catalog.CONDITIONS.items()},
        "availability": {k: v["label"] for k, v in catalog.AVAILABILITY.items()},
        "applications": catalog.APPLICATIONS,
        "limits": catalog.LIMITS, "minKeywords": catalog.MIN_KEYWORDS, "maxKeywords": catalog.MAX_KEYWORDS,
        "maxImageMB": MAX_IMAGE // (1024 * 1024), "maxVideoMB": MAX_VIDEO // (1024 * 1024),
        "siteUrl": SITE_URL, "mediaUrl": catalog.MEDIA_URL,
    }


def serve():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    if not load_users():
        log.warning("no admin users yet: run '%s set-password <username>'", sys.argv[0])
    if REBUILD_CMD:
        threading.Thread(target=rebuild_worker, daemon=True).start()
    host, _, port = LISTEN.rpartition(":")
    server = ThreadingHTTPServer((host or "127.0.0.1", int(port)), Handler)
    server.daemon_threads = True
    log.info("website admin listening on %s, catalogue %s", LISTEN, CATALOG_DIR)
    server.serve_forever()


def main():
    args = sys.argv[1:]
    if args[:1] == ["serve"]:
        return serve()
    if args[:1] == ["set-password"] and len(args) == 2:
        username = args[1].strip().lower()
        if sys.stdin.isatty():
            password = getpass.getpass("New password: ")
            if password != getpass.getpass("Repeat: "):
                raise SystemExit("Passwords do not match.")
        else:
            password = sys.stdin.readline().rstrip("\n")
        if len(password) < 12:
            raise SystemExit("Use at least 12 characters.")
        users = load_users()
        users[username] = {"hash": hash_password(password), "updated_at": now()}
        save_users(users)
        print(f"Password set for {username}.")
        return
    if args[:1] == ["remove-user"] and len(args) == 2:
        users = load_users()
        users.pop(args[1].strip().lower(), None)
        save_users(users)
        print(f"Removed {args[1]}.")
        return
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
