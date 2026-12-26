# MA Medics Website

Static multi-page website. No dependencies beyond Python 3.

## Edit
- Contact details, address and hours: `site.json` (used on every page)
- Domain: `domain` in `site.json` drives canonical URLs, the sitemap, social previews and the email address. Override per build with `SITE_DOMAIN=example.com python3 build.py`.
- Page content: `src/pages/` (each file starts with a title/description comment)
- Header, footer, navigation and icons: `build.py`
- Styles and scripts: `src/assets/`

## Stock (website admin panel)
Products are managed at https://mamedics.com/admin/ (see `admin/catalog_admin.py`) and stored outside
git in `CATALOG_DIR` (`/var/lib/mamedics-catalog` on the server, `website/.catalog` locally):
`products.json` plus `media/products/`. Every published product gets its own page at
`/stock/<slug>` with gallery, videos, price (and an optional cut-off promotional price),
a WhatsApp button that pre-fills the product details, specifications, automatic and custom FAQs,
ItemPage structured data, sitemap image entries and
llms.txt lines. `/stock` (main menu: Stock) lists them with filters, search and sorting, and
`{{catalog:featured|all|machine|probe|wireless|veterinary}}` in a page source embeds a stock section.
`{{catalog:comparison}}` lists in-stock machines and their probe details in the price guide.
Product and Offer markup is limited to individual listings with visible prices. Search terms
in the admin panel are optional aliases for the stock filter. Shared logic lives in `catalog.py`.

Local admin panel (needs Pillow):

    python3 admin/catalog_admin.py set-password me
    CATALOG_LISTEN=127.0.0.1:8093 CATALOG_ORIGIN=http://127.0.0.1:8093 CATALOG_SECURE_COOKIE=0 \
      CATALOG_SITE_URL=http://127.0.0.1:8000 CATALOG_REBUILD_CMD="python3 build.py" \
      python3 admin/catalog_admin.py serve

## Blog

Open **Blog** at `/admin/#/posts` to create a draft, publish, edit or withdraw a post.
Select a call to action for the enquiry form and related pages. The first tag labels
the article. All tags appear in the topic filter at `/blog`. The editor accepts up to
six tags and twelve search phrases, separated by commas. The first publication locks
the URL. Publishing or withdrawing a post uses the same rebuild queue as stock.

The five initial articles live in `posts/*.md`. The filename is the permanent slug.
Separate the header from the body with a blank line. The editor supports paragraphs,
`## Heading`, bullet lines starting with `- `, `**bold**`, `[stock](/stock)` and
HTTPS reference links. Use a blank line between blocks. HTML is escaped.

Admin edits and new posts live in the optional `posts` object in the existing
catalogue file. An edited post overrides its source file on every rebuild, including
when unpublished. Back up the catalogue with the stock media. Only published posts
appear in generated pages, related links, both sitemaps, RSS at `/blog.xml` and
the two llms files. Links to withdrawn articles revert to plain text.

## Build
    python3 -m unittest test_blog
    python3 build.py
    python3 check_seo.py

Output is written to `dist/`, including `sitemap.xml` and `robots.txt`.

## Preview
    python3 preview.py 8000

Open http://127.0.0.1:8000/blog to check the public pages and clean URLs.

## Deploy
Upload the contents of `dist/` to any static host (cPanel hosting, Netlify, Cloudflare Pages, Vercel).

Enquiry forms open WhatsApp or the visitor's email app with the request pre-filled, so no server is required.

## SEO
Every page starts with a front matter comment. Keys:
- `title` (keep under 50 characters; " | MA Medics" is appended) and `description` (under 160)
- Optional `ogtitle` and `ogdescription` override the title and description for link previews only.
  The default image is `src/assets/img/ma-medics-share.jpg` (1200 x 630, logo centered for square crops).
  Stock pages use the catalog photo when available.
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
