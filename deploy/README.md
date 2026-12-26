# Production deployment

Everything runs on one server, `vps-db897ffb.vps.ovh.ca` (139.99.106.21, Ubuntu 26.04),
behind Cloudflare.

| Site | Served by | Source |
| --- | --- | --- |
| https://mamedics.com (www redirects) | nginx, static files in `/var/www/mamedics/current` | `website/` |
| https://erp.mamedics.com | nginx reverse proxy to Docker Compose on 127.0.0.1:4780 | `erp/` |

## Automatic deploys

A GitHub Actions **self-hosted runner** (`mamedics-prod`) runs on the server as the `deploy`
user, so no GitHub-hosted minutes are used.

- Push to `master` touching `website/**` runs `.github/workflows/website.yml`, which calls
  `deploy/website.sh`: build, publish to a new release folder, switch `current` atomically,
  keep the last 5 releases, smoke test.
- Push to `master` touching `erp/**` runs `.github/workflows/erp.yml`, which calls
  `deploy/erp.sh`: pin the current stable Chromium for the PDF renderer, build
  `mamedics-erp:<sha>`, run migrations (bootstrap), restart web and worker, wait for
  `/api/v1/health`, keep the last 3 images.
- Pull requests from branches in this repository build the website or run ERP checks. Pull
  requests from forks never run on the server, and GitHub requires approval for all outside
  contributors.

Manual deploy or rollback, on the server:

```bash
sudo -u deploy /srv/mamedics/repo/deploy/website.sh            # deploy current checkout
ls /var/www/mamedics/releases                                   # website rollback:
sudo -u deploy ln -sfn /var/www/mamedics/releases/<release> /var/www/mamedics/current
docker images mamedics-erp                                      # ERP rollback: set
sudo -u deploy nano /etc/mamedics/erp.env                       # OPENBOOKS_IMAGE=mamedics-erp:<old-sha>
cd /srv/mamedics/repo/erp && sudo -u deploy docker compose -p mamedics-erp --env-file /etc/mamedics/erp.env up -d
```

## Server layout

| Path | Purpose |
| --- | --- |
| `/etc/mamedics/erp.env` | ERP secrets and settings (owner `deploy`, mode 600) |
| `/etc/mamedics/cloudflare.env` | Cloudflare API token, zone and account IDs (root only) |
| `/etc/letsencrypt/cloudflare.ini` | Token for certbot DNS validation (root only) |
| `/var/www/mamedics/releases`, `current` | Website releases and the live symlink |
| `/srv/mamedics/repo` | Checkout for manual operations |
| `/srv/mamedics/cache` | Cached Chromium pins |
| `/home/deploy/actions-runner` | GitHub runner (systemd service `actions.runner.*`) |

## Backups

`/usr/local/sbin/mamedics-erp-backup` runs nightly at 02:00 (`/etc/cron.d/mamedics-erp-backup`)
and writes a compressed `pg_dump` of the ERP database to `/srv/mamedics/backups`, keeping 14
days. Log: `/var/log/mamedics-erp-backup.log`. Copy backups off the server regularly; a backup
on the same machine does not protect against losing the server.

Restore only into an empty database (for example after recreating the `postgres-data`
volume), with web and worker stopped:

```bash
gunzip -c /srv/mamedics/backups/erp-<date>.sql.gz | docker exec -i mamedics-erp-postgres-1 psql -U openbooks_owner -d openbooks
```

## Email (Mailcow)

Business email runs on the same server with [Mailcow](https://mailcow.email) in
`/opt/mailcow-dockerized` (Postfix, Dovecot, Rspamd spam filtering, ClamAV and SOGo).
SnappyMail is the staff webmail frontend; see [the mail deployment guide](mail/README.md)
for the 2026-12-05 integration, employee mailbox creation, validation and rollback.

| Address | Purpose |
| --- | --- |
| https://webmail.mamedics.com | Webmail for staff (SnappyMail) |
| https://webmail.mamedics.com/SOGo/ | Existing SOGo calendars, contacts and webmail |
| https://webmail.mamedics.com/admin | Admin panel: create mailboxes, aliases, quotas, 2FA |
| `mail.mamedics.com` | IMAP 993 (SSL), SMTP 465 (SSL) or 587 (STARTTLS) for phones and Outlook |

Mailboxes: `info@`, `sales@`, `service@`, `noreply@` (website sender). Aliases `postmaster@`,
`abuse@` and `dmarc@` deliver to `info@`.

How it fits the server:

- Mailcow's web interface listens on 127.0.0.1:8443 only; nginx serves it as
  `webmail.mamedics.com` behind Cloudflare. `autodiscover` and `autoconfig` set up mail apps.
- Only ports 25, 465, 587 and 993 are public. POP3, plain IMAP and Sieve are bound to localhost.
- The certificate `mail.mamedics.com` (also webmail, autodiscover, autoconfig) comes from certbot;
  `/etc/letsencrypt/renewal-hooks/deploy/mailcow-certs` copies it into Mailcow on renewal.
- Mailcow bans IPs after repeated failed logins (its own netfilter container).

DNS (Cloudflare): `mail` A and AAAA (DNS only), MX 10 `mail.mamedics.com`,
SPF `v=spf1 mx ip4:139.99.106.21 ip6:2402:1f00:8000:800::54d8 -all`, DKIM selector `dkim`
(2048-bit), DMARC `p=none` with reports to `dmarc@` (tighten to `quarantine` once reports are
clean), TLS-RPT, and SRV records for autodiscover, IMAPS and submission.

Reverse DNS for 139.99.106.21 and 2402:1f00:8000:800::54d8 should be `mail.mamedics.com`
(OVH control panel, IP section).

Backups: `/usr/local/sbin/mamedics-mail-backup` runs nightly at 02:30 into
`/srv/mamedics/backups/mail`, keeping 7 days. Restore with
`./helper-scripts/backup_and_restore.sh restore` in the Mailcow folder.

Updates: `cd /opt/mailcow-dockerized && sudo ./update.sh` (monthly, after reading the release notes).

## Website forms (enquiry service)

The Contact, Request a Quote and Book a Service forms post to `/api/enquiry`, which nginx proxies
(10 requests per minute per visitor, 32 KB maximum) to `mamedics-enquiry`, a hardened systemd
service running `website/api/enquiry_service.py` as the unprivileged `enquiry` user.

| Form | Delivered to |
| --- | --- |
| Request a Quote | `sales@mamedics.com` |
| Book a Service | `sales@mamedics.com` |
| Contact | `info@mamedics.com` |

- Spam protection: Cloudflare Turnstile (managed mode), a honeypot field and a per-visitor limit.
- Every enquiry is stored first in `/var/lib/mamedics-enquiry/enquiries.db` (SQLite) with a
  reference such as `MA-261201-4F2A`, so nothing is lost if email delivery fails.
- Team emails come from `noreply@` with Reply-To set to the customer. Customers who give an email
  address receive a confirmation with their reference.
- Visitors can still send the same enquiry through WhatsApp.
- Secrets live in `/etc/mamedics/enquiry.env` (root only): Turnstile secret and the `noreply@`
  SMTP password. The public Turnstile site key is `turnstileSiteKey` in `website/site.json`.
- Deploys: `deploy/website.sh` installs a changed service file to `/srv/mamedics/enquiry` and
  restarts the service (the deploy user may restart only this unit).

List recent enquiries on the server:

```bash
sudo sqlite3 -header -column /var/lib/mamedics-enquiry/enquiries.db \
  "SELECT ref, created_at, form, name, phone, email, team_email_status FROM enquiries ORDER BY id DESC LIMIT 20"
```

## Website admin panel (stock and blog)

https://mamedics.com/admin/ manages products and blog posts. nginx proxies `/admin/` (100 MB uploads)
to `mamedics-catalog-admin`, a hardened service running `website/admin/catalog_admin.py` as the
`catalog` user on 127.0.0.1:8092, and serves uploaded media from `/media/products/` directly.

| Path | Purpose |
| --- | --- |
| `/var/lib/mamedics-catalog/products.json` | Product catalogue, blog overrides and shared revision number |
| `/var/lib/mamedics-catalog/media/products/` | Pictures (WebP 480/960/1600 px plus a JPEG for social previews) and videos |
| `/var/lib/mamedics-catalog/users.json` | Admin users, scrypt password hashes (mode 600) |
| `/srv/mamedics/catalog-admin` | Installed service code (`deploy/website.sh` updates and restarts it) |
| `/srv/mamedics/site-src` | Copy of the deployed website source used for catalogue rebuilds |

Publishing: each change writes `rebuild.request`; `mamedics-website-rebuild.path` starts
`mamedics-website-rebuild.service` (user `deploy`), which runs `deploy/website.sh` from
`/srv/mamedics/site-src` and publishes a new release within about a minute. The admin panel shows
"Updating website" until the live release carries the new revision. A daily timer (00:05 PKT)
rebuilds so ended promotions disappear. IndexNow receives only the URLs whose `lastmod` changed.

Users:

```bash
sudo -u catalog python3 -I /srv/mamedics/catalog-admin/catalog_admin.py set-password <username>
sudo -u catalog python3 -I /srv/mamedics/catalog-admin/catalog_admin.py remove-user <username>
```

Sign-in is limited to 6 failed attempts per IP in 15 minutes; sessions last 12 hours (4 idle).
Back up `/var/lib/mamedics-catalog` with the other data; media can be large (videos up to 95 MB).

## TLS and Cloudflare

- DNS: `mamedics.com` and `erp.mamedics.com` A records and a `www` CNAME, all proxied.
- Cloudflare SSL mode **Full (strict)**, Always Use HTTPS, minimum TLS 1.2.
- Origin certificate from Let's Encrypt via the Cloudflare DNS challenge, renewed automatically
  by `certbot.timer`; nginx reloads after renewal.

## Security

- SSH: user `ubuntu` only, key or password, no root login, 3 attempts per connection,
  fail2ban (1 hour ban, 1 week for repeat offenders).
- Firewall (ufw): SSH open; ports 80 and 443 accept **Cloudflare only**, so the origin cannot
  be reached directly. `mamedics-cloudflare-ips` refreshes the ranges weekly (nginx real IP and
  firewall).
- nginx: version hidden, HSTS, CSP on the website, nosniff, frame and referrer policies,
  unknown hosts rejected.
- Docker services bind to 127.0.0.1 only; logs rotated; secrets generated with `openssl rand`.
- Kernel network hardening (`/etc/sysctl.d/99-mamedics-hardening.conf`) and unattended
  security upgrades.

Config files in `deploy/nginx/` and `deploy/cloudflare-ips.sh` are the sources for the
server copies. nginx changes are applied manually:

```bash
sudo cp deploy/nginx/mamedics.conf /etc/nginx/sites-available/ && sudo nginx -t && sudo systemctl reload nginx
```
