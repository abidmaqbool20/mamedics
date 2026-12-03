<?xml version="1.0" encoding="UTF-8"?>
<!-- Renders /sitemap.xml as a readable page in browsers. Search engines read the XML and ignore this. -->
<xsl:stylesheet version="1.0"
  xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
  xmlns:s="http://www.sitemaps.org/schemas/sitemap/0.9">
  <xsl:output method="html" encoding="UTF-8" indent="yes"/>
  <xsl:template match="/">
    <html lang="en">
      <head>
        <meta charset="utf-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1"/>
        <meta name="robots" content="noindex, follow"/>
        <title>XML Sitemap | MA Medics</title>
        <style>
          :root { color-scheme: light dark; --ink:#0f172a; --muted:#64748b; --line:#e2e8f0; --bg:#f8fafc; --card:#fff; --link:#6a3fd0; }
          @media (prefers-color-scheme: dark) { :root { --ink:#e2e8f0; --muted:#94a3b8; --line:#1e293b; --bg:#020617; --card:#0f172a; --link:#c29afa; } }
          * { box-sizing: border-box; }
          body { margin:0; font:15px/1.6 system-ui, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; color:var(--ink); background:var(--bg); }
          header { padding:40px 16px 28px; color:#fff; background:linear-gradient(120deg,#0a8f88,#57ace2 55%,#6a3fd0); }
          .wrap { max-width:1100px; margin:0 auto; }
          h1 { margin:0 0 6px; font-size:1.9rem; }
          header p { margin:0; opacity:.92; }
          header a { color:#fff; }
          main { padding:24px 16px 48px; }
          .card { background:var(--card); border:1px solid var(--line); border-radius:14px; overflow:hidden; }
          table { width:100%; border-collapse:collapse; }
          th, td { text-align:left; padding:12px 16px; border-bottom:1px solid var(--line); vertical-align:top; }
          th { font-size:.78rem; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); }
          tr:last-child td { border-bottom:0; }
          td a { color:var(--link); text-decoration:none; word-break:break-all; }
          td a:hover { text-decoration:underline; }
          td.date { white-space:nowrap; color:var(--muted); }
        </style>
      </head>
      <body>
        <header>
          <div class="wrap">
            <h1>MA Medics XML Sitemap</h1>
            <p><xsl:value-of select="count(s:urlset/s:url)"/> pages. This file helps search engines and AI assistants find every page.
              <a href="/sitemap.html">Browse the visual sitemap</a> or <a href="/">return to the website</a>.</p>
          </div>
        </header>
        <main>
          <div class="wrap card">
            <table>
              <thead><tr><th>Page URL</th><th>Last updated</th></tr></thead>
              <tbody>
                <xsl:for-each select="s:urlset/s:url">
                  <tr>
                    <td><a href="{s:loc}"><xsl:value-of select="s:loc"/></a></td>
                    <td class="date"><xsl:value-of select="s:lastmod"/></td>
                  </tr>
                </xsl:for-each>
              </tbody>
            </table>
          </div>
        </main>
      </body>
    </html>
  </xsl:template>
</xsl:stylesheet>
