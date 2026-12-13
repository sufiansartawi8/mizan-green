# Data model

## Taxonomy (app/rules/*.json -> `Activity`)
| Field | Notes |
|---|---|
| id | internal, e.g. `energy.solar_pv` |
| jngt_code | code as printed in JNGT; `Not found` until verified |
| sector, name, name_ar, objective, description | |
| source_ref | JNGT page/clause |
| verification | `status` draft/verified, `verified_by`, `verified_on`, `note` |
| inputs[] | questions for the credit officer (`number`/`boolean`/`select`/`text`) |
| criteria[] | see below |
| required_documents[] | evidence checklist |

`Criterion`: `id, field, operator, value, kind (eligibility|technical|dnsh|mss|exclusion|evidence), on_fail (red|amber), basis (jngt|eco), description, fail_message, source_ref, verification`.

`basis = eco` marks ECO's own interpretation where JNGT gives no simplified MSME/retail method (e.g. use of proceeds, DNSH declaration). Must be disclosed as such to banks.

## Loan (`LoanRequest`)
bank_ref, borrower_name, borrower_type (corporate|sme|individual), activity_id, cbj_sector, cbj_section (Annex 2 Template 1), governorate, amount_jod, outstanding_jod, granted_on, tenor_months, purpose, answers{}.

## Output
- `ScreeningResult`: verdict (green|amber|red|insufficient_information), per-criterion results with source and status, `uses_draft_rules`, missing_fields.
- Verdict logic: any failed `on_fail=red` criterion -> Red; else any missing answer -> Insufficient; else any failed `on_fail=amber` -> Amber; else Green.
- Template 3: aligned (Green only, pending CBJ definition) stock at period end and half-year flow, in thousand JD and % of total credit facilities. Loan register sheet = audit trail.

## Open items
- Template 3 official row labels/cells: from `cbj_annex2_seed.json` (not yet uploaded).
- Whether Amber counts as "taxonomy-aligned" in Template 3: Not found.
- Grid emission factor: Not found.
