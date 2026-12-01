#!/usr/bin/env python3
"""MA Medics website enquiry service.

Receives the Contact, Request a Quote and Book a Service forms as JSON on
POST /api/enquiry (proxied by nginx to 127.0.0.1:8091), then:

1. validates the request (known form, size limits, Cloudflare Turnstile,
   honeypot, per-visitor rate limit),
2. stores the enquiry in SQLite with a reference number, so nothing is lost
   even if email delivery fails,
3. emails it to the responsible mailbox with Reply-To set to the customer,
4. sends the customer a confirmation when they gave an email address.

Standard library only. Configuration comes from the environment
(EnvironmentFile=/etc/mamedics/enquiry.env in the systemd unit).
"""
import datetime
import html
import json
import logging
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import threading
import time
import urllib.parse
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN = os.environ.get("ENQUIRY_LISTEN", "127.0.0.1:8091")
DB_PATH = os.environ.get("ENQUIRY_DB", "/var/lib/mamedics-enquiry/enquiries.db")
SMTP_HOST = os.environ.get("SMTP_HOST", "mail.mamedics.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))
SMTP_USER = os.environ.get("SMTP_USER", "noreply@mamedics.com")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
TURNSTILE_SECRET = os.environ.get("TURNSTILE_SECRET", "")
SENDER_NAME = "MA Medics"
COMPANY_PHONE = "+92 335 4212002"
SITE_URL = "https://mamedics.com"

FORMS = {
    "quote": {"to": "sales@mamedics.com", "title": "Quotation request"},
    "service": {"to": "service@mamedics.com", "title": "Service request"},
    "contact": {"to": "info@mamedics.com", "title": "General enquiry"},
}
MAX_BODY = 32 * 1024
MAX_FIELDS = 40
MAX_LABEL = 60
MAX_VALUE = 4000
RATE_LIMIT = 5  # submissions per visitor per window
RATE_WINDOW = 600  # seconds
EMAIL_RE = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[A-Za-z]{2,}$")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

log = logging.getLogger("enquiry")
_hits = {}
_hits_lock = threading.Lock()


def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS enquiries ("
        " id INTEGER PRIMARY KEY, ref TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL,"
        " form TEXT NOT NULL, name TEXT, email TEXT, phone TEXT, fields_json TEXT NOT NULL,"
        " ip TEXT, user_agent TEXT, team_email_status TEXT, customer_email_status TEXT)"
    )
    return conn


def rate_limited(ip):
    now = time.monotonic()
    with _hits_lock:
        recent = [t for t in _hits.get(ip, []) if now - t < RATE_WINDOW]
        if len(recent) >= RATE_LIMIT:
            _hits[ip] = recent
            return True
        recent.append(now)
        _hits[ip] = recent
        if len(_hits) > 10000:  # bound memory under abuse
            for key in list(_hits)[:5000]:
                _hits.pop(key, None)
    return False


def verify_turnstile(token, ip):
    if not TURNSTILE_SECRET:
        log.warning("TURNSTILE_SECRET not set; refusing submission")
        return False
    data = urllib.parse.urlencode({"secret": TURNSTILE_SECRET, "response": token, "remoteip": ip}).encode()
    try:
        with urllib.request.urlopen(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify", data=data, timeout=10
        ) as resp:
            return bool(json.load(resp).get("success"))
    except Exception as exc:  # network errors fail closed
        log.error("turnstile verification failed: %s", exc)
        return False


def clean(text, limit):
    text = CONTROL_RE.sub("", str(text)).strip()
    return text[:limit]


def parse_fields(raw):
    """Return a list of (label, value) pairs from the client payload."""
    if not isinstance(raw, list) or not raw or len(raw) > MAX_FIELDS:
        raise ValueError("invalid fields")
    out = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("invalid field")
        label = clean(item.get("label", ""), MAX_LABEL)
        value = clean(item.get("value", ""), MAX_VALUE)
        if label and value:
            out.append((label, value))
    return out


def field(fields, *labels):
    wanted = {l.lower() for l in labels}
    for label, value in fields:
        if label.lower() in wanted:
            return value
    return ""


def send(msg):
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=30) as smtp:
        smtp.login(SMTP_USER, SMTP_PASSWORD)
        smtp.send_message(msg)


def base_message(subject, to, reply_to=None):
    msg = EmailMessage()
    msg["From"] = formataddr((SENDER_NAME, SMTP_USER))
    msg["To"] = to
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="mamedics.com")
    return msg


def team_email(form, ref, fields, name, email, phone, ip):
    cfg = FORMS[form]
    reply_to = formataddr((name, email)) if email else None
    msg = base_message(f"{cfg['title']} {ref} from {name}", cfg["to"], reply_to)
    lines = [f"{cfg['title']} received from the website.", f"Reference: {ref}", ""]
    lines += [f"{label}: {value}" for label, value in fields]
    lines += ["", f"Submitted: {datetime.datetime.now().strftime('%d %b %Y, %I:%M %p')} (PKT)", f"Visitor IP: {ip}"]
    if phone:
        digits = re.sub(r"\D", "", phone)
        if digits.startswith("0"):
            digits = "92" + digits[1:]
        lines.append(f"WhatsApp: https://wa.me/{digits}")
    msg.set_content("\n".join(lines))
    rows = "".join(
        f"<tr><th style='text-align:left;padding:8px 12px;background:#f4f8fc;border-bottom:1px solid #e2e9f2;"
        f"width:32%;vertical-align:top'>{html.escape(label)}</th><td style='padding:8px 12px;"
        f"border-bottom:1px solid #e2e9f2;white-space:pre-wrap'>{html.escape(value)}</td></tr>"
        for label, value in fields
    )
    msg.add_alternative(
        f"<div style='font-family:Arial,sans-serif;color:#0b1626;max-width:640px'>"
        f"<h2 style='margin:0 0 4px'>{html.escape(cfg['title'])}</h2>"
        f"<p style='margin:0 0 16px;color:#5f6f84'>Reference <strong>{ref}</strong> from the website</p>"
        f"<table style='border-collapse:collapse;width:100%;border:1px solid #e2e9f2'>{rows}</table>"
        f"<p style='color:#5f6f84;font-size:13px'>Reply to this email to answer the customer directly.</p></div>",
        subtype="html",
    )
    send(msg)


def customer_email(form, ref, name, email):
    cfg = FORMS[form]
    msg = base_message(f"We received your {cfg['title'].lower()} ({ref})", formataddr((name, email)), cfg["to"])
    first = name.split()[0] if name.split() else "there"
    text = (
        f"Dear {first},\n\n"
        f"Thank you for contacting MA Medics. We have received your {cfg['title'].lower()} "
        f"and our team will respond within one business day.\n\n"
        f"Your reference number is {ref}.\n\n"
        f"For urgent matters, call or WhatsApp us on {COMPANY_PHONE}.\n\n"
        f"Kind regards,\nMA Medics\nHuman and veterinary ultrasound, Faisalabad, Pakistan\n{SITE_URL}\n"
    )
    msg.set_content(text)
    msg.add_alternative(
        f"<div style='font-family:Arial,sans-serif;color:#0b1626;max-width:600px;line-height:1.6'>"
        f"<p>Dear {html.escape(first)},</p>"
        f"<p>Thank you for contacting <strong>MA Medics</strong>. We have received your "
        f"{html.escape(cfg['title'].lower())} and our team will respond within one business day.</p>"
        f"<p>Your reference number is <strong>{ref}</strong>.</p>"
        f"<p>For urgent matters, call or WhatsApp us on <a href='https://wa.me/923354212002'>{COMPANY_PHONE}</a>.</p>"
        f"<p>Kind regards,<br>MA Medics<br><span style='color:#5f6f84'>Human and veterinary ultrasound, "
        f"Faisalabad, Pakistan</span><br><a href='{SITE_URL}'>mamedics.com</a></p></div>",
        subtype="html",
    )
    send(msg)


def handle(payload, ip, user_agent):
    """Process one submission. Returns (http_status, response_dict)."""
    form = payload.get("form")
    if form not in FORMS:
        return 400, {"ok": False, "error": "Unknown form."}
    if payload.get("website"):  # honeypot: bots fill hidden fields
        log.info("honeypot triggered from %s", ip)
        return 200, {"ok": True, "ref": "MA-" + secrets.token_hex(3).upper()}
    if rate_limited(ip):
        return 429, {"ok": False, "error": "Too many submissions. Please try again in a few minutes or contact us on WhatsApp."}
    if not verify_turnstile(str(payload.get("token", "")), ip):
        return 400, {"ok": False, "error": "Security check failed. Please refresh the page and try again."}
    try:
        fields = parse_fields(payload.get("fields"))
    except ValueError:
        return 400, {"ok": False, "error": "The form could not be read. Please try again."}

    name = field(fields, "Name")
    email = field(fields, "Email")
    phone = field(fields, "Phone")
    if not name or not (phone or email):
        return 400, {"ok": False, "error": "Please provide your name and a phone number or email."}
    if email and not EMAIL_RE.match(email):
        return 400, {"ok": False, "error": "Please check your email address."}

    ref = "MA-" + datetime.datetime.now().strftime("%y%m%d") + "-" + secrets.token_hex(2).upper()
    conn = db()
    with conn:
        conn.execute(
            "INSERT INTO enquiries (ref, created_at, form, name, email, phone, fields_json, ip, user_agent)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (ref, datetime.datetime.now().isoformat(timespec="seconds"), form, name, email, phone,
             json.dumps(fields, ensure_ascii=False), ip, user_agent[:300]),
        )

    team_status = customer_status = "skipped"
    try:
        team_email(form, ref, fields, name, email, phone, ip)
        team_status = "sent"
    except Exception as exc:
        team_status = f"failed: {exc}"[:300]
        log.error("team email for %s failed: %s", ref, exc)
    if email:
        try:
            customer_email(form, ref, name, email)
            customer_status = "sent"
        except Exception as exc:
            customer_status = f"failed: {exc}"[:300]
            log.error("customer email for %s failed: %s", ref, exc)
    with conn:
        conn.execute("UPDATE enquiries SET team_email_status=?, customer_email_status=? WHERE ref=?",
                     (team_status, customer_status, ref))
    conn.close()
    log.info("enquiry %s (%s) stored; team=%s customer=%s", ref, form, team_status, customer_status)
    return 200, {"ok": True, "ref": ref, "confirmation": customer_status == "sent"}


class Handler(BaseHTTPRequestHandler):
    server_version = "MAMedicsEnquiry"
    sys_version = ""

    def log_message(self, fmt, *args):  # route access logs through logging
        log.debug("%s - %s", self.client_address[0], fmt % args)

    def respond(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/enquiry/health":
            return self.respond(200, {"ok": True})
        self.respond(404, {"ok": False})

    def do_POST(self):
        if self.path != "/api/enquiry":
            return self.respond(404, {"ok": False})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self.respond(413, {"ok": False, "error": "Request too large."})
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self.respond(415, {"ok": False, "error": "Unsupported request."})
        try:
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError
        except ValueError:
            return self.respond(400, {"ok": False, "error": "Invalid request."})
        ip = self.headers.get("X-Real-IP") or self.client_address[0]
        try:
            status, body = handle(payload, ip, self.headers.get("User-Agent", ""))
        except Exception:
            log.exception("unhandled error")
            status, body = 500, {"ok": False, "error": "Something went wrong. Please contact us on WhatsApp."}
        self.respond(status, body)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    db().close()
    host, port = LISTEN.rsplit(":", 1)
    server = ThreadingHTTPServer((host, int(port)), Handler)
    log.info("enquiry service listening on %s", LISTEN)
    server.serve_forever()


if __name__ == "__main__":
    main()
