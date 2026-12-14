# Mizan Green

Screens bank loan requests (SME, corporate, individual) against the Jordan National Green Taxonomy (JNGT, Jan 2026) and fills CBJ Annex 2 Template 3 (Green Finance Report).

**Ownership:** code written for Sufyan Sartawi's entry to the JOIN Fincubator Green Finance Corporate Challenge. Final owning entity (ECO Consult or a new company) is pending written agreement; the repo will transfer to that owner. Do not reuse outside this project without that agreement.

**Status:** demo build. Every taxonomy rule is `draft` until verified against the JNGT PDF by a named person. Not for credit decisions.

## Run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload     # http://localhost:8000
pip install pytest httpx && pytest -q
```

## How it works

- `app/rules/*.json`: one file per JNGT activity: questions, criteria, source page, `draft`/`verified` status, documents to collect. Adding an activity = adding a JSON file.
- `app/engine.py`: evaluates criteria -> Green / Amber / Red / Insufficient information.
- `app/template3.py`: rolls screened loans into Template 3 (stock and half-year flow, thousand JD, % of total facilities) plus a loan register sheet.
- `app/main.py`: phone-first web UI and `POST /api/screen` JSON API.
- See `docs/data-model.md`.

## Config

| Env var | Meaning |
|---|---|
| `MIZAN_DB` | SQLite path (default `mizan.db`) |
| `GRID_EF_KG_PER_KWH` | Overrides the DRAFT grid factor in `app/data/parameters.json` (0.537, Jordan BTR p.13, unverified) |
| `GRID_EF_SOURCE` | Citation for the factor |
| `ADMIN_TOKEN` | Enables `POST /admin/reset` to clear demo data |

## Deploy

Railway reads `railway.json` (start command, `/healthz`) and deploys on every push to `main`.

## Interface and Arabic

- `app/static/app.css`: the whole design system (tokens at the top). Templates carry structure only.
- `app/i18n_ar.py`: hand-written Arabic with a glossary at the top; `app/i18n.py` holds older machine drafts that it overrides. English strings are the keys. Taxonomy criteria quoted from the JNGT stay in English.
- Arabic needs one read-through by a native Arabic-speaking banker before a bank sees it.
