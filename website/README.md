# MA Medics Website

Static multi-page website. No dependencies beyond Python 3.

## Edit
- Contact details, address and hours: `site.json` (used on every page)
- Domain: `domain` in `site.json` drives canonical URLs, the sitemap, social previews and the email address. Override per build with `SITE_DOMAIN=example.com python3 build.py`.
- Page content: `src/pages/` (each file starts with a title/description comment)
- Header, footer, navigation and icons: `build.py`
- Styles and scripts: `src/assets/`

## Build
    python3 build.py
    python3 check_seo.py

Output is written to `dist/`, including `sitemap.xml` and `robots.txt`.

## Preview
    cd dist && python3 -m http.server 8000

## Deploy
Upload the contents of `dist/` to any static host (cPanel hosting, Netlify, Cloudflare Pages, Vercel).

Enquiry forms open WhatsApp or the visitor's email app with the request pre-filled, so no server is required.

## SEO
Every page starts with a front matter comment. Keys:
- `title` (keep under 50 characters; " | MA Medics" is appended) and `description` (under 160)
- `service: <name>` adds Service structured data (service pages)
- `faq: yes` builds FAQPage data from the page's FAQ items
- `article: yes` with `published: YYYY-MM-DD` and `headline:` marks a guide as an Article
- `pagetype: AboutPage | ContactPage | CollectionPage` sets the page type
- `audience: <text>` sets who a `service:` page is for (defaults to human and veterinary customers)

Organization, LocalBusiness (address, map, hours, both phone numbers, service area), WebSite and
BreadcrumbList data are generated for every page by `seo.py`. The sitemap's `lastmod` comes from each
explicit modified date or the source file's last Git commit, falling back to the file modification date.

The build converts internal quote and service parameters to browser-only form presets. Keep the existing query syntax in page sources. Legacy inbound query links still work.
The SEO check reads generated pages and validates sitemap coverage, metadata, structured data, internal destinations and fragments.
