# Ishara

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
- Three separate results per screening (`ScreeningResult.eligibility`, `.dnsh`, `.safeguards`): green eligibility of the asset as a traffic light, do no significant harm of the asset as yes/no, minimum social safeguards of the company as yes/no. The overall `verdict` is Green only when all three hold (JNGT FAQs v8 Q1.4, p.2).
- `app/data/borrower_scope.json` (ECO method, draft): safeguards are not asked of individuals or households (JNGT Box 4-1, p.17: enterprise level); large companies get the two generic DNSH questions (climate risk, environmental law and EIA) on every activity (JNGT Boxes 4-3 to 4-7, pp.18-20; FAQs 3.7, p.8).
- The rule files' `proceeds_to_*` questions are not asked: the wizard's single "Does the whole loan pay for this?" step covers them (`engine.asked`). Unanswered counts as met; an explicit No still fails.
- Bank admin, "How this bank connects": lead generation, bank system integration (`POST /api/screen`), or both. API-only banks are not listed to borrowers. The loan-system list is a placeholder; no connector is built.
- `app/template3.py`: rolls screened loans into Template 3 (stock and half-year flow, thousand JD, % of total facilities) plus a loan register sheet, one row per loan line.
- Loan lines: a facility can be split into lines (`LoanRequest.lines`), each with its own JNGT activity, result and amount. Only Green lines count (JNGT FAQs v8 Q3.6, p.8). Bank side only; the borrower flow is unchanged.
- Two keys: the loan officer verifies documents, then a second person (role Credit risk, or the admin) signs off the green result. Nobody signs off their own verification, and any later change to the file voids the sign-off (`evidence.digest`). Template 3 counts signed-off files only. This is an ECO control, not a JNGT or CBJ requirement.
- Template 3 Section 2 (rows 11-12): treasury enters green bonds, sukuk and shares by hand on `/report`; rows stay blank until something is entered. Basis: Annex 2, Template 3, note in cell A17.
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
