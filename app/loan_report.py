"""The report for one loan: a first page a banker can read in a minute, then the full trail.

We assemble, the bank verifies (decision of 17 Dec 2026). Page 1: result, the three results, where the
evidence comes from, what is still outstanding and who owes it, the Template 3 line. Annex: every line with
its question, answer, evidence source, status and printed page. Nothing is decided here.
"""
from __future__ import annotations

import re

from . import dnsh_tools, eia, location_screen, mitigation, safeguards, suppliers
from . import evidence_sources as es
from .engine import SC_KINDS, three
from .evidence import doc_key
from .models import Activity, LoanRequest, ScreeningResult


def _answer(v) -> str:
    if v is True:
        return "Yes"
    if v is False:
        return "No"
    return "Not answered" if v in (None, "") else str(v)


def supplier_doc_keys(loan: LoanRequest, res: ScreeningResult) -> set[str]:
    """Checklist documents that the supplier's product record says the supplier provides."""
    product, _ = suppliers.filled(loan.answers, res.activity_id)
    return {doc_key(d) for d in product["documents"]} if product else set()


def sc_ref(act: Activity | None) -> str:
    """Short JNGT reference for the activity's technical screening criteria, e.g. 'JNGT s.4.6, Activity 1, p.74'."""
    if not act:
        return "JNGT"
    m = re.search(r"(s\.[\d.]+)\s+[^,]*,\s*(Activity \d+),(?:\s*Green [A-Z],)?\s*printed (pp?\.[\d-]+)", act.source_ref or "")
    return f"JNGT {m.group(1)}, {m.group(2)}, {m.group(3)}" if m else (act.source_ref or "JNGT").split("(PDF")[0].strip(" ,")


def build(loan: LoanRequest, res: ScreeningResult, act: Activity | None, state=None, green_jod: float = 0.0,
          mss_held=(), uploads: dict | None = None, meta: dict | None = None) -> dict:
    btype = res.borrower_type or getattr(loan.borrower_type, "value", loan.borrower_type)
    answers = loan.answers or {}
    product, from_supplier = suppliers.filled(answers, res.activity_id)
    labels = {f.key: f.label for f in act.inputs} if act else {}
    hazard = dnsh_tools.hazard_screen(loan.governorate)
    areas = dnsh_tools.protected_areas(loan.governorate)
    docs = {d.key: d for d in state.docs} if state else {}
    uploads = uploads or {}
    share = None
    if loan.eligible_amount_jod is not None and loan.amount_jod:
        share = loan.eligible_amount_jod / loan.amount_jod

    def rows(kinds, annex):
        out = []
        for r in res.results:
            if r.kind not in kinds:
                continue
            k = r.field
            if (k or "").startswith("proceeds_to_") and answers.get(k) in (None, ""):
                # not asked as a question: the loan's eligible amount states it (FAQ 3.6, p.8)
                ans = "Whole loan, as stated by the borrower" if share in (None, 1) else f"Part of the loan: {share:.0%}, as stated by the borrower"
            else:
                ans = _answer(answers.get(k)) if k else ""
            out.append({"question": labels.get(k, r.description), "answer": ans, "evidence": es.line(loan, res, k, docs, uploads),
                        "passed": r.passed, "message": r.message if r.passed is False else "",
                        "source": r.source_ref, "basis": r.basis, "status": r.status.value, "field": k, "annex": annex})
        return out

    green, dnsh, mss = rows(SC_KINDS, 1), rows(("dnsh",), 2), rows(("mss",), 3)
    every = green + dnsh + mss
    counts = [(g, sum(1 for x in every if x["evidence"]["group"] == g)) for g in es.GROUPS]
    for x in every:
        x["evidence"]["simple"] = es.simple(x["evidence"]["group"])
    simple = {s: sum(1 for x in every if x["evidence"]["simple"] == s) for s in es.SIMPLE_ORDER}
    out_all = es.outstanding(loan, res, state, uploads)
    for o in out_all:
        o["simple"] = es.simple(o["status"])
    waiting = [o for o in out_all if o["simple"] == "Waiting"]

    def part(xs):
        return {s: sum(1 for x in xs if x["evidence"]["simple"] == s) for s in es.SIMPLE_ORDER}
    depth = safeguards.depth(btype, answers)
    for i in depth["items"]:
        i["held"] = doc_key(i["text"]) in set(mss_held)
    confirmed = bool(state and state.status == "confirmed" and green_jod > 0)
    fields = {x["field"] for x in dnsh}
    meta = meta or {}
    pin = meta.get("pin")
    site = None
    if pin and dnsh:
        try:
            site = location_screen.screen(pin["lat"], pin["lon"])
        except Exception:
            site = None
    hz = hazard if fields & dnsh_tools.HAZARD_FIELDS else None
    eia_res = eia.lookup(res.activity_id, answers, loan.governorate) if fields & eia.FIELDS else None
    # Supplier documents become annexes: one per document the product record holds, then the borrower's uploads.
    annex_docs = []
    if product:
        for i, d in enumerate(product["documents"], 1):
            annex_docs.append({"no": i, "title": d, "from": product["supplier"], "product": product["name"],
                               "on_file": product["on_file"], "kind": "supplier"})
    for key, files in uploads.items():
        for f in files:
            annex_docs.append({"no": len(annex_docs) + 1, "title": docs[key].label if key in docs else key, "from": "Borrower upload",
                               "file": f, "kind": "upload"})
    return {
        "three": three(res), "sc_ref": sc_ref(act), "green": green, "dnsh": dnsh, "mss": mss, "counts": [c for c in counts if c[1]], "lines": len(every),
        "outstanding": out_all, "waiting": waiting, "simple": simple,
        "borrower_owes": sum(1 for o in waiting if o["who"] == "Borrower"),
        "parts": [part(green), part(dnsh), part(mss)],
        "supports": [x for x in every if x["passed"] and x["evidence"]["simple"] != "Waiting"][:5],
        "against": [x for x in every if x["passed"] is False],
        "product": product, "from_supplier": sorted(from_supplier),
        "declaration": answers.get(es.DECLARATION_KEY), "declaration_text": es.DECLARATION_TEXT,
        "hazard": hz, "hazard_nodata": [h["name"] for h in (hz or {}).get("rows", []) if h["level"] == "no-data"],
        "areas": areas if fields & dnsh_tools.AREA_FIELDS else None,
        "eia": eia_res, "pin": pin, "site": site,
        "site_loaded": bool(site) and any((site.get(k) or {}).get("loaded", True) is not False
                                          for k in ("biodiversity", "heritage", "groundwater_vulnerability")), "district": meta.get("district"),
        "measures": mitigation.measures(res.activity_id, answers, hz, site, eia_res) if dnsh else None,
        "measures_status": mitigation.STATUS, "annex_docs": annex_docs,
        "depth": depth, "btype": btype, "draft": res.uses_draft_rules,
        "confirmed": confirmed, "green_jod": green_jod,
    }
