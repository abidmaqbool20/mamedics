# MA Medics

Monorepo for **MA Medics**, Faisalabad, Pakistan: a supplier of new and refurbished human and
veterinary ultrasound machines, probes and wireless Doppler scanners, with probe repair, hardware
repair, software services and doorstep maintenance across Pakistan.

This repository holds every MA Medics software project in one place, with shared tooling,
CI and conventions.

| Project | Path | Stack | Purpose |
| --- | --- | --- | --- |
| **Website** | [`website/`](website/) | Python 3 static site generator, HTML, CSS, JS | Public marketing website at [mamedics.com](https://mamedics.com) |
| **ERP** | [`erp/`](erp/) | Node.js 24, TypeScript, Next.js, PostgreSQL | Accounting and business operations, based on [openbooks](https://github.com/braedonsaunders/openbooks) |

## Repository layout

```
.
├── .github/            CI/CD workflows, Dependabot, code owners, PR template
├── deploy/             Production deploy scripts, nginx config, server docs
├── erp/                ERP application (npm workspaces: schema, engine, web, packages/*)
├── website/            Marketing website generator
│   ├── src/pages/      Page content (HTML fragments with front matter)
│   ├── src/assets/     CSS, JavaScript, images
│   ├── build.py        Builds the site into website/dist/
│   ├── seo.py          Structured data (schema.org JSON-LD)
│   └── site.json       Business details: domain, phones, address, map, social
├── Makefile            Common commands for both projects
└── README.md
```

## Getting started

Prerequisites: Git, Python 3.10 or newer, Node.js 24 and npm, and Docker for the ERP database.

```bash
git clone git@github.com:abidmaqbool20/mamedics.git
cd mamedics
make help
```

### Website

```bash
make website-build     # build into website/dist/
make website-serve     # build, then serve at http://localhost:8000
```

The generator has no dependencies beyond the Python standard library. The build fails on unknown
tokens or em dashes, so a green build means the content is valid. See
[`website/README.md`](website/README.md) for page front matter, SEO keys and deployment.

### ERP

```bash
make erp-install       # npm ci
make erp-check         # static checks, typecheck and lint, as run in CI
```

Configuration, database setup and running the application are documented in
[`erp/README.md`](erp/README.md). Copy `erp/.env.example` to `erp/.env` and never commit real
credentials. `erp/.env.compose` and `erp/compose.override.yaml` are local only and ignored.

## Continuous integration and deployment

Every push to `master` deploys automatically to production, using a self-hosted GitHub Actions
runner on the MA Medics server (no GitHub-hosted minutes):

| Workflow | Trigger | What it does |
| --- | --- | --- |
| `website.yml` | changes under `website/` | Builds the site and publishes it to https://mamedics.com |
| `erp.yml` | changes under `erp/` | Builds the ERP image, migrates and restarts https://erp.mamedics.com |

Pull requests from branches in this repository build or check the affected project without
deploying. Server layout, rollback and security are documented in
[`deploy/README.md`](deploy/README.md).

The upstream openbooks workflows are kept in `erp/.github/` for reference. GitHub does not run
workflows from subfolders, so they are inactive here.

## Working conventions

- **Branches:** `master` is always deployable. Work on short-lived branches named
  `feature/…`, `fix/…` or `content/…`, and merge through pull requests.
- **Commits:** write imperative, scoped messages, for example `website: add veterinary page`
  or `erp: fix invoice rounding`.
- **Reviews:** code owners are listed in [`.github/CODEOWNERS`](.github/CODEOWNERS).
- **Secrets:** never commit `.env` files, keys or credentials.

## Keeping the ERP up to date with openbooks

The ERP started from a snapshot of openbooks and does not carry its commit history. The original
project is configured as the `upstream` remote for reference:

```bash
git fetch upstream
git log --oneline upstream/main      # review recent upstream changes
```

Port upstream fixes by reviewing the relevant upstream commits and applying them under `erp/`, for
example with `git show <commit> | git apply --directory=erp`. Run `make erp-check` before merging.

## Licensing

- `erp/` is derived from openbooks and remains under the **GNU Affero General Public License v3.0**.
  See [`erp/LICENSE`](erp/LICENSE) and [`erp/NOTICE`](erp/NOTICE).
- `website/` content, branding and logo are © MA Medics. All rights reserved.
