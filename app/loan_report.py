"""The report for one loan: a first page a banker can read in a minute, then the full trail.

We assemble, the bank verifies (decision of 17 Dec 2026). Page 1: result, the three results, where the
evidence comes from, what is still outstanding and who owes it, the Template 3 line. Annex: every line with
its question, answer, evidence source, status and printed page. Nothing is decided here.
"""
from __future__ import annotations

import re
from .i18n import make_t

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
    measures = mitigation.measures(res.activity_id, answers, hz, site, eia_res) if dnsh else None
    climate = climate_rows(res.activity_id, hz, measures)
    if measures and climate:      # hazard measures are shown in the climate table, not twice
        measures = {**measures, "other": [m for m in measures["rows"] if m["card"] not in _HAZ_CARDS]}
    elif measures:
        measures = {**measures, "other": measures["rows"]}
    against = [x for x in every if x["passed"] is False]
    # Evidence register (Annex D): every document once, with who gives it and where it stands.
    register = [dict(o) for o in out_all]
    for d in (state.docs if state else []):
        if d.checked:
            register.append({"label": d.label, "who": "Bank" if d.source == es.BANK else ("Borrower" if d.source == "borrower" else "Supplier"),
                             "when": "", "status": "Verified by the bank", "simple": "Confirmed", "key": d.key})
    # A criterion line must not say "Waiting" for a document the register already holds (e.g. the supplier's quotation).
    held = {r["label"]: r for r in register if r["simple"] != "Waiting"}
    for x in every:
        ev = x["evidence"]
        if ev.get("simple") == "Waiting" and ev.get("group") == "Due":
            hit = held.get((ev.get("detail") or "").rsplit(": ", 1)[0])
            if hit:
                ev.update(simple=hit["simple"], group=hit["status"], detail=hit["label"])
    trio = three(res)
    owed = [o for o in waiting if o["who"] != "Bank"]     # the bank's own KYC file is not "missing" from the borrower
    # A map finding whose measure is due before approval keeps DNSH open, whatever the borrower declared.
    due = [mitigation.BEFORE_APPROVAL[f["code"]] for f in (site or {}).get("findings") or []
           if f["code"] in mitigation.BEFORE_APPROVAL
           and any(m.get("before_approval") and m["finding"] == f["text"] for m in (measures or {}).get("rows") or [])]
    due = list(dict.fromkeys(due))
    if due and not confirmed and trio[1]["value"] == "Yes":
        trio[1]["value"], trio[1]["css"] = engine_open()
        owed = [{"label": d, "who": "Borrower", "when": "Before approval", "status": "Waiting", "simple": "Waiting"} for d in due] + owed
    reasons = _reasons(trio, green, dnsh, mss, depth, site, measures, hz)
    if due and not confirmed and len(reasons) > 1 and not any(x["passed"] is False for x in dnsh):
        reasons[1] = "Site assessment due before approval (Annex B)"
    nxt = _next_steps(against, waiting, depth, measures, confirmed, res, state)
    if due and not confirmed and not against:
        nxt = (["Do not approve before the site assessment is received."] + nxt)[:3]
    return {
        "reasons": reasons, "next": nxt, "register": register, "missing": owed[:3], "missing_more": max(0, len(owed) - 3),
        "three": trio, "sc_ref": sc_ref(act), "green": green, "dnsh": dnsh, "mss": mss, "counts": [c for c in counts if c[1]], "lines": len(every),
        "outstanding": out_all, "waiting": waiting, "simple": simple,
        "borrower_owes": sum(1 for o in waiting if o["who"] == "Borrower"),
        "parts": [part(green), part(dnsh), part(mss)],
        "supports": [x for x in every if x["passed"] and x["evidence"]["simple"] != "Waiting"][:5],
        "against": against,
        "product": product, "from_supplier": sorted(from_supplier),
        "declaration": answers.get(es.DECLARATION_KEY), "declaration_text": es.DECLARATION_TEXT,
        "hazard": hz, "hazard_nodata": [h["name"] for h in (hz or {}).get("rows", []) if h["level"] == "no-data"],
        "areas": areas if fields & dnsh_tools.AREA_FIELDS else None,
        "eia": eia_res, "pin": pin, "site": site, "slope": dnsh_tools.slope_at(pin["lat"], pin["lon"]) if pin and dnsh else None,
        "site_loaded": bool(site) and any((site.get(k) or {}).get("loaded", True) is not False
                                          for k in ("biodiversity", "heritage", "groundwater_vulnerability")), "district": meta.get("district"),
        "measures": measures,
        "measures_status": mitigation.STATUS, "climate": climate, "annex_docs": annex_docs,
        "depth": depth, "btype": btype, "draft": res.uses_draft_rules,
        "confirmed": confirmed, "green_jod": green_jod,
    }


def site_due(loan, res, meta, state=None) -> list[str]:
    """What a map finding makes due before approval (same rule as page 1 of the report). Empty once the bank
    has confirmed the file, when there is no pin, or when no finding asks for it."""
    pin = (meta or {}).get("pin")
    if not pin or (state and state.status == "confirmed") or not any(r.kind == "dnsh" for r in res.results):
        return []
    try:
        site = location_screen.screen(pin["lat"], pin["lon"])
    except Exception:
        return []
    rows = mitigation.measures(res.activity_id, loan.answers or {}, None, site, None).get("rows") or []
    due = [mitigation.BEFORE_APPROVAL[f["code"]] for f in site.get("findings") or []
           if f["code"] in mitigation.BEFORE_APPROVAL and any(m.get("before_approval") and m["finding"] == f["text"] for m in rows)]
    return list(dict.fromkeys(due))


def three_site(res, due) -> list[dict]:
    """The three results, with DNSH kept open while a site assessment is due."""
    trio = three(res)
    if due and trio[1]["value"] == "Yes":
        trio[1]["value"], trio[1]["css"] = engine_open()
        trio[1]["note"] = "Site assessment due before approval"
    return trio


def engine_open():
    from .engine import YES_NO
    return YES_NO["open"]


def _waiting_note(rows) -> str:
    n = sum(1 for x in rows if x["evidence"]["simple"] == "Waiting")
    return f"; {n} awaiting documents" if n else ""


def _reasons(trio, green, dnsh, mss, depth, site, measures, hz) -> list[str]:
    """One line per JNGT condition for page 1: why it stands where it stands."""
    out = []
    fail = next((x for x in green if x["passed"] is False), None)
    if fail:
        out.append(fail["message"] or fail["question"])
    elif trio[0]["value"] in ("Not in the taxonomy",):
        out.append("The financed activity is not listed in the JNGT")
    else:
        met = sum(1 for x in green if x["passed"])
        out.append(f"{met} of {len(green)} technical screening criteria met{_waiting_note(green)}")
    fail = next((x for x in dnsh if x["passed"] is False), None)
    if fail:
        out.append(fail["message"] or fail["question"])
    elif not dnsh:
        out.append("No DNSH criteria apply to this activity")
    else:
        bits = []
        n_find = len((site or {}).get("findings") or [])
        if n_find:
            bits.append(f"{n_find} location finding{'s' if n_find > 1 else ''}")
        n_meas = len((measures or {}).get("rows") or [])
        if n_meas:
            bits.append(f"{n_meas} mitigation measure{'s' if n_meas > 1 else ''} to apply")
        if not bits:
            bits.append("No significant harm found")
        out.append(", ".join(bits) + _waiting_note(dnsh))
    if not depth["applies"]:
        out.append("Not required for individual borrowers")
    else:
        fail = next((x for x in mss if x["passed"] is False), None)
        emp = f"{depth['employees']} employees, " if depth.get("employees") is not None else ""
        pending = any(x["passed"] is None or x["evidence"]["simple"] == "Waiting" for x in mss)
        out.append(fail["message"] if fail else ((f"{emp}the bank checks the labour law evidence in Annex C" if pending
                                                  else f"{emp}labour law evidence listed in Annex C") if emp else
                                                 ("The bank checks the labour law evidence in Annex C" if pending
                                                  else "Labour law evidence listed in Annex C")))
    return out


def _next_steps(against, waiting, depth, measures, confirmed, res, state) -> list[str]:
    """At most three actions for the bank, most urgent first."""
    steps = []
    if against and res.verdict.value == "amber":
        steps.append("Do not report this facility as green: it is a transition (Amber) activity.")
        if any(o["who"] != "Bank" for o in waiting):
            steps.append("Collect the missing items listed above if the bank records transition lending.")
        steps.append("Tell the borrower which change would make it Green (Annex A).")
        return steps
    if against:
        steps.append("Do not report this facility as green. The condition not met is shown above.")
        steps.append("Tell the borrower which change would make it aligned, if any (Annex A).")
        return steps
    if confirmed:
        steps.append("Report the aligned amount in CBJ Template (3) at the next half-yearly return.")
        steps.append("Keep this report and Annex D on the credit file.")
        return steps
    if any(o["who"] != "Bank" for o in waiting):
        steps.append("Collect the missing items listed above.")
    located = any("map check" in (m.get("basis") or "") for m in (measures or {}).get("rows") or [])
    if located:         # a finding at the map pin: its measure comes before the routine checks
        steps.append("Make the measures in Annex B conditions of the facility.")
    steps.append("Check each Ready item in Annex D against the original and mark it Confirmed.")
    if depth["applies"]:
        steps.append("Hold the minimum safeguards evidence listed in Annex C.")
    if (measures or {}).get("rows") and not located:
        steps.append("Make the measures in Annex B conditions of the facility.")
    steps.append("Once all three conditions are confirmed, report the facility in CBJ Template (3).")
    return steps[:3]


_HAZ_CARDS = {v[0] for v in mitigation.HAZARD.values()}
_ROOF_WHY = {"LS": "Not relevant to a rooftop: the array sits on an existing building, not on a slope.",
             "DG": "Not relevant to a rooftop: the system uses water only for occasional panel cleaning."}


def climate_rows(activity_id: str | None, hz: dict | None, measures: dict | None) -> list[dict]:
    """One row per hazard rated High or Medium: what it means for this loan and what the bank receives."""
    by_card = {m["card"]: m for m in (measures or {}).get("rows", [])}
    out = []
    for h in (hz or {}).get("rows", []):
        if h["level"] not in ("HIG", "MED"):
            continue
        card = mitigation.HAZARD.get(h["code"], (None,))[0]
        row = {"name": h["name"], "title": h["title"], "level": h["level"], "card": card, "receives": "Nothing"}
        if card in by_card:
            row.update(action=by_card[card]["measure"], receives=by_card[card]["receives"], asked=True)
        elif (activity_id or "").startswith("transport."):
            row["action"] = "Information only for a vehicle loan. No measure is asked."
        elif activity_id != "energy.solar_pv":
            row["action"] = "No measure is written yet for this loan type."
        else:
            row["action"] = _ROOF_WHY.get(h["code"], "No measure is written for this hazard.")
        out.append(row)
    return out

_PG = re.compile(r"printed (pp?)\.\s?([\d]+(?:-[\d]+)?)")
_PG2 = re.compile(r"\b(pp?)\.\s?([\dxvi]+(?:-[\d]+)?)")
_BOX = re.compile(r"Box(?:es)? (\d-\d(?:, \d-\d)*)")
_FAQ = re.compile(r"FAQs?(?: \(CBJ\))? (\d\.\d(?:, \d\.\d)*)")


def sref(source: str, lang: str = "en") -> str:
    """Short form of a taxonomy reference for the tables: the box or FAQ number and the printed page.
    The full reference stays in the rule file. Text that is not a JNGT reference goes through the translator."""
    s = source or ""
    if not ("JNGT" in s or "New Buildings" in s or s.startswith("Act.")):
        return make_t(lang)(s)
    ar = lang == "ar"
    first = s.split(";")[0]
    faq, box = _FAQ.search(first), _BOX.search(first)
    pg = _PG.search(s) if not (faq or box) else (_PG.search(first) or _PG2.search(first))
    if not pg and not (faq or box):
        pg = _PG2.search(s)
    page = ""
    if pg:
        page = (("ص " if ar else "p.") if pg.group(1) == "p" else ("ص " if ar else "pp.")) + pg.group(2)
    if faq and not _PG.search(first) and not box:
        head = ("الأسئلة الشائعة للتصنيف " if ar else "JNGT FAQ ") + faq.group(1)
    elif box:
        head = ("التصنيف، المربع " if ar else "JNGT Box ") + box.group(1)
    elif "Glossary" in first:
        head = "التصنيف، المصطلحات" if ar else "JNGT Glossary"
    else:
        head = "التصنيف" if ar else "JNGT"
    sep = "، " if ar else ", " if head not in ("JNGT",) else " "
    return head + (sep + page if page else "")
