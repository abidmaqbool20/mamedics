/**
 * Product identity shown to users: browser titles, installed-app names,
 * emails, authenticator labels and fallback organization names. One source,
 * so the deployment's branding never drifts between screens.
 *
 * The application is derived from OpenBooks under the GNU AGPL v3. Section 13
 * requires offering the corresponding source to users interacting with it
 * over a network; `sourceUrl` is linked from the application for that reason.
 */
export const BRAND = {
  /** Full product name, e.g. page titles and installed-app name. */
  product: "MA Medics ERP",
  /** Short name for tight spaces (home-screen label, authenticator issuer). */
  short: "MA Medics",
  /** Company name used as the fallback organization name. */
  company: "MA Medics",
  /** One-line product description. */
  description: "Business management for MA Medics: sales, service, inventory and accounting.",
  /** Public repository with this deployment's complete source (AGPL v3 §13). */
  sourceUrl: "https://github.com/abidmaqbool20/mamedics",
  /** Upstream project this application is derived from. */
  upstream: { name: "OpenBooks", url: "https://github.com/braedonsaunders/openbooks", license: "AGPL-3.0" },
} as const;
