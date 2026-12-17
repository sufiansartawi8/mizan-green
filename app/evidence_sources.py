"""Where the evidence for each line comes from, and where it stands. Our method, not JNGT text.

Model agreed on 17 Dec 2026: the tool assembles the evidence and the bank verifies it. So nothing here says
"verified" unless a bank officer ticked the document. Sources follow rules/coverage/Evidence_coverage_v1.xlsx.
Basis: supplier documents are accepted evidence (FAQ Example 1, p.10; Example 3, p.11); qualitative evidence
is enough for small or low-risk activities (JNGT notes to Boxes 4-5 and 4-6, printed p.20; s.1.6, pp.7-8);
safeguards rest on the bank's own due diligence (FAQ 3.7, p.8).
"""
from __future__ import annotations

from datetime import date

from . import suppliers
from .evidence import BANK, DOCS, doc_key

SUP, JOB, CERT, TOOL, DECL, BANKF, DOC = ("Supplier record", "Supplier or contractor, per job", "Certifier or energy auditor",
                                          "Tool screen and borrower declaration", "Borrower declaration", "Bank's own file",
                                          "Borrower document")
SOURCE_OF = {
    **{k: SUP for k in ("technology", "equipment_type", "label_class", "vehicle_category", "powertrain", "durable_components",
                        "pv_end_of_life", "battery_waste_plan", "battery_eol", "type_approved", "water_fixtures")},
    **{k: JOB for k in ("condition", "safety_good_practice", "grid_permit", "hazardous_ok", "cd_waste", "timber_70")},
    **{k: CERT for k in ("certification", "third_party", "reduction_20", "reduction_method")},
    **{k: TOOL for k in ("climate_risk_screen", "sensitive_area", "site_ok")},
    **{k: DECL for k in ("env_compliance", "no_fossil_lock_in", "no_fossil_increase", "brownfield", "fossil_cargo", "waste_ok",
                         "fleet_age_target", "dnsh_ok")},
    "mss_ok": BANKF,
}
DECLARED = (TOOL, DECL)
DECLARATION_KEY = "declaration"
DECLARATION_TEXT = ("I declare that these answers are true to the best of my knowledge, and that I will give the bank "
                    "supporting documents if it asks.")
# When a per-job document can exist. Our reading of the workflow, in draft.
ON_COMPLETION = ("Installer qualification or completion certificate", "Distribution company approval (net metering / wheeling) or permit",
                 "Green building certificate or RSS energy performance certificate", "Energy assessment showing the whole-building reduction",
                 "Contractor statement: fixtures, hazardous materials, waste", "Site and materials statement from contractor or consultant")
# status -> (group for the summary, css)
GROUPS = ["Verified by the bank", "On file from supplier", "Declared by borrower", "For the bank to confirm", "Received, bank to verify",
          "Stated, not yet declared", "Due", "Not answered"]


# What a reader sees: three statuses only (Suf, 17 Dec 2026). The longer wording stays as the detail.
SIMPLE = {"Verified by the bank": "Confirmed", "On file from supplier": "Ready", "Declared by borrower": "Ready",
          "Received, bank to verify": "Ready"}
SIMPLE_ORDER = ["Ready", "Waiting", "Confirmed"]


def simple(text: str) -> str:
    """Ready = evidence is on file. Waiting = something named is still owed. Confirmed = the bank has checked it."""
    for k, v in SIMPLE.items():
        if (text or "").startswith(k) or (text or "").startswith("Declared by"):
            return v if (text or "").startswith(k) else "Ready"
    return "Waiting"


def source_of(key: str | None) -> str:
    if key and key.startswith("proceeds_to_"):
        return DOC
    return SOURCE_OF.get(key or "", DECL)


def declared_fields(act, answers: dict) -> list[str]:
    """Questions the borrower's declaration covers: the declaration and tool-informed ones that have an answer."""
    seen, out = set(), []
    for c in act.criteria if act else []:
        k = c.field
        if k not in seen and source_of(k) in DECLARED and answers.get(k) not in (None, ""):
            seen.add(k)
            out.append(k)
    return out


def make_declaration(act, answers: dict, name: str) -> dict | None:
    keys = declared_fields(act, answers)
    if not keys or not (name or "").strip():
        return None
    return {"name": name.strip()[:80], "at": date.today().isoformat(), "values": {k: answers[k] for k in keys}}


def undeclared(act, answers: dict) -> list[str]:
    d = (answers or {}).get(DECLARATION_KEY) or {}
    vals = d.get("values", {})
    return [k for k in declared_fields(act, answers or {}) if k not in vals or str(vals[k]) != str(answers[k])]


def line(loan, res, key: str | None, docs: dict, uploads: dict) -> dict:
    """Evidence source and status of one criterion line."""
    answers = loan.answers or {}
    src = source_of(key)
    product, from_supplier = suppliers.filled(answers, res.activity_id)
    label = DOCS.get(key or "", (None,))[0]
    d = docs.get(doc_key(label)) if label else None
    decl = answers.get(DECLARATION_KEY) or {}
    asked = not (key or "").startswith("proceeds_to_")
    if d and d.checked:
        group, detail = "Verified by the bank", d.label
    elif asked and answers.get(key) in (None, ""):
        group, detail = "Not answered", ""
    elif key in from_supplier:
        src, group, detail = SUP, "On file from supplier", f"{product['supplier']}, product record of {product.get('on_file', 'date not recorded')}"
    elif src == BANKF:
        group, detail = "For the bank to confirm", label or ""
    elif src in DECLARED:
        if key in decl.get("values", {}) and str(decl["values"][key]) == str(answers.get(key)):
            group, detail = "Declared by borrower", f"{decl['name']}, {decl['at']}"
        else:
            group, detail = "Stated, not yet declared", ""
    else:
        if src == SUP:
            src = JOB                                  # no supplier record used: the document comes with the job
        if d and uploads.get(d.key):
            group, detail = "Received, bank to verify", d.label
        else:
            group, detail = "Due", (label or "") + (": " + when(label) if label else "")
    return {"source": src, "group": group, "detail": detail}


def when(label: str) -> str:
    return "on completion" if label in ON_COMPLETION else "before disbursement"


def outstanding(loan, res, state, uploads: dict) -> list[dict]:
    """Documents the bank has not yet verified: what it is, who owes it, when, and where it stands."""
    answers = loan.answers or {}
    product, _ = suppliers.filled(answers, res.activity_id)
    sup_docs = {doc_key(x) for x in product["documents"]} if product else set()
    decl = answers.get(DECLARATION_KEY)
    out = []
    for d in state.docs if state else []:
        if d.checked:
            continue
        if d.source == BANK:
            who, due, status = "Bank", "before approval", "For the bank to confirm"
        elif d.label.startswith("Borrower declaration"):
            who, due = "Borrower", "in the application"
            status = f"Declared by {decl['name']}, {decl['at']}" if decl else "Not yet declared"
        elif d.key in sup_docs:
            who, due, status = "Supplier", "already given", "On file from supplier: bank to check against the record"
        else:
            who = "Borrower" if d.source == "borrower" else "Supplier, contractor or certifier"
            due = when(d.label)
            status = "Received, bank to verify" if uploads.get(d.key) else "Due"
        out.append({"label": d.label, "who": who, "when": due, "status": status, "key": d.key})
    order = {"Due": 0, "Not yet declared": 0, "Received, bank to verify": 1, "For the bank to confirm": 2}
    return sorted(out, key=lambda x: order.get(x["status"], 3))
