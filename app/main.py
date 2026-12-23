"""Ishara web app (FastAPI + Jinja, phone-first)."""
from __future__ import annotations

import hmac
import json
import os
from datetime import date, datetime, timedelta, timezone

from jinja2 import pass_context
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import db
from . import workspace as ws
from .engine import SCOPE, activity_of, asked, three, load_activities, scoped, screen, visible_activities
from .evidence import BANK_SIDE_FIELDS, doc_key, file_state, signoff_record
from .suggest import suggestions
from . import applications as apps
from . import breakdown
from . import cbj
from . import duplicates
from . import features
from . import dnsh_tools, eia, loan_report, location_screen, safeguards, savings, suppliers
from . import evidence_sources as es
from .scorecard import sme_card
from .models import BorrowerType, LoanLine, LoanRequest, ScreeningResult
from .template3 import VERDICT_LABEL, OtherGreen, aligned_amount, build_xlsx, compute, eligible_share, half_year, parts

BASE = Path(__file__).parent
templates = Jinja2Templates(directory=BASE / "templates")
templates.env.globals["VERDICT_LABEL"] = VERDICT_LABEL
templates.env.globals["VERDICT_SHORT"] = {k: v.split(" (")[0] for k, v in VERDICT_LABEL.items()}


def _lang_ctx(request):
    q = request.query_params.get("lang")      # the report can be printed in either language without switching the app
    lang = q if q in ("en", "ar") else request.cookies.get("lang", "en")
    from .i18n import make_t, money
    t = make_t(lang)
    return {"lang": lang, "t": t, "mvp": features.MVP, "COMING_SOON": features.COMING_SOON,
            "aname": lambda a: (getattr(a, "name_ar", None) or t(a.name)) if lang == "ar" else a.name,
            "bname": lambda b: (b.get("name_ar") if lang == "ar" else None) or b["name"],
            "jd": lambda x, unit=True: money(x, lang, unit)}


templates.context_processors = [_lang_ctx]
templates.env.globals["TICKET"] = ws.TICKET
# Product name shown everywhere. Change here (or set BRAND_NAME) when the brand changes; colours live in :root of static/app.css.
BRAND = os.environ.get("BRAND_NAME", "Verdit")
templates.env.globals["BRAND"] = BRAND
# Ticket states in the user's words
templates.env.globals["USER_TICKET"] = {"new": "Received", "in_review": "Being reviewed", "docs_missing": "Needs documents",
                                        "approved": "Approved", "rejected": "Not approved"}

app = FastAPI(title="Ishara")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates.env.globals["ASSET_V"] = str(int((BASE / "static" / "app.css").stat().st_mtime))


@app.on_event("startup")
def _seed():
    from .demo import seed_if_empty
    fresh = seed_if_empty()
    if not fresh and os.environ.get("DEMO_SEED", "1") != "0":
        from .demo import seed_ready_cases
        seed_ready_cases()                             # adds ready cases introduced after this database was first seeded
    ws.seed_users(BANKS)
    if fresh and os.environ.get("DEMO_BOOK", "1") != "0":
        from .demo_book import seed_book
        seed_book(BANKS)
        for n in range(0 if features.MVP else 3):      # Basalt Bank shows the "both" view: tickets plus loans from its loan system
            api_file("basalt-bank", demo_api_loan(n))
        demo_bank_figures()
    from .i18n import absorb
    absorb(load_activities().values())

CBJ_SECTIONS = json.loads((BASE / "data" / "cbj_sections.json").read_text(encoding="utf-8"))["sections"]
GOVERNORATES = json.loads((BASE / "data" / "governorates.json").read_text(encoding="utf-8"))["governorates"]
EXPLAIN = json.loads((BASE / "data" / "explain.json").read_text(encoding="utf-8"))


def explain(activity_id: str, key: str, lang: str = "en") -> dict:
    """Plain-language help for one question on the users side: the question in plain words, why it
    is asked and what to pick when it does not apply. It never changes a rule (data/explain.json)."""
    x = EXPLAIN["questions"].get(f"{activity_id}:{key}") or EXPLAIN["questions"].get(key) or {}
    ar = lang == "ar"
    out = {k: (x.get(k + "_ar") if ar else None) or x.get(k) for k in ("q", "why", "na")}
    out["na_opt"] = x.get("na_opt")
    return out


def rule_ref(act, key: str) -> dict:
    """Where the rule behind a question is printed: first criterion that reads this answer."""
    c = next((c for c in act.criteria if c.field == key), None) if act else None
    return {"ref": c.source_ref, "basis": c.basis, "kind": c.kind} if c else {}


templates.env.globals["explain"] = explain


@pass_context
def nice_date(ctx, v) -> str:
    """ISO date or datetime -> '13 Dec 2026' (with the time when there is one). Arabic: 13/12/2026."""
    if not v:
        return ""
    txt = v.isoformat() if hasattr(v, "isoformat") else str(v)
    try:
        d = date.fromisoformat(txt[:10])
    except ValueError:
        return txt
    clock = f", {txt[11:16]}" if len(txt) >= 16 and txt[13] == ":" else ""
    if ctx.get("lang") == "ar":
        return f"{d.day}/{d.month}/{d.year}{clock}"
    return f"{d.day} {d.strftime('%b')} {d.year}{clock}"


templates.env.filters["nice"] = nice_date
templates.env.globals["rule_ref"] = rule_ref
PURPOSES = json.loads((BASE / "data" / "purposes.json").read_text(encoding="utf-8"))["purposes"]
ALLOWED_UPLOADS = {"image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf"}
MAX_UPLOAD = 5 * 1024 * 1024
BANKS = json.loads((BASE / "data" / "banks.json").read_text(encoding="utf-8"))["banks"]


# How a bank receives green loan requests. A bank picks one or both (Bank admin).
INTEGRATION = {"leads": "Lead generation", "api": "Bank system integration (API)", "both": "Both"}
# Placeholders until banks tell us which loan systems they run. No connector is built yet.
LOAN_SYSTEMS = ["Not chosen yet", "Appian", "Moody's", "Loan origination system (LOS)", "Core banking system", "Other"]


def _bank(slug: str) -> dict:
    b = BANKS.get(slug)
    if not b:
        raise HTTPException(404, "Unknown bank link")
    return {"slug": slug, "integration": "leads", "loan_system": LOAN_SYSTEMS[0], **b, **ws.bank_overrides(slug)}


def _named(p: dict, activity_id: str | None) -> dict:
    """The buildings product also covers equipment loans; show it under a name that fits the loan."""
    if activity_id == "construction.ee_equipment" and p.get("name") == "Green Building Loan":
        return {**p, "name": "Energy-Saving Equipment Loan"}
    return p


def offer_for(bank: dict, activity_id: str | None) -> dict:
    for p in bank["products"]:
        if activity_id in p["activities"]:
            return _named(p, activity_id)
    return next(p for p in bank["products"] if "*" in p["activities"])


def matching_offers(activity_id: str | None) -> list[dict]:
    """Marketplace: every bank with a dedicated green product for this activity (fictional banks)."""
    out = []
    takes_leads = [s for s in BANKS if view_mode(_bank(s)) != "api"]   # API-only banks take no leads
    for slug in takes_leads:
        b = _bank(slug)
        p = next((p for p in b["products"] if activity_id in p["activities"]), None)
        if p:
            out.append({"bank": b, "offer": _named(p, activity_id)})
    if not out:   # no dedicated product anywhere: show general green business loans
        out = [{"bank": _bank(s), "offer": offer_for(_bank(s), activity_id)} for s in takes_leads]
    return sorted(out, key=lambda o: -o["offer"]["max_tenor_months"])


def _state(loan_id: int, res: ScreeningResult, meta: dict | None = None):
    meta = db.get_meta(loan_id) if meta is None else meta
    return file_state(activity_of(res), res, meta.get("checked", {}), meta)


templates.env.globals["asked"] = asked
templates.env.globals["three"] = three
templates.env.globals["three_site"] = loan_report.three_site
templates.env.globals["site_due"] = loan_report.site_due
templates.env.globals["sref"] = loan_report.sref


def confirmed_ids(files) -> set[int]:
    return {loan.id for loan, res, meta in files if _state(loan.id, res, meta).status == "confirmed"}


# Catalogue entries whose Green/Amber text points to a threshold table not in criteria_text.
PDF_TABLE_IDS = {"cat.agriculture.a4", "cat.manufacturing.a2", "cat.manufacturing.a3",
                 "cat.manufacturing.a4", "cat.manufacturing.a10"}


def _stage(q: dict) -> int:
    """Order of the questions on screen: is it green (step 3), does it harm anything else (step 4),
    safeguards (step 5), then figures that decide nothing. The order within a step is the rule file's."""
    k = q.get("kind")
    return 3 if k == "dnsh" else 4 if k == "mss" else 5 if k is None else 2


@app.get("/api/dnsh-tools")
def api_dnsh_tools(governorate: str = "", activity: str = "", capacity_kwp: str = ""):
    """What the free tools return for a governorate: hazard levels and the listed reserves."""
    return {"hazard": dnsh_tools.hazard_screen(governorate), "areas": dnsh_tools.protected_areas(governorate),
            "hazard_fields": sorted(dnsh_tools.HAZARD_FIELDS), "area_fields": sorted(dnsh_tools.AREA_FIELDS),
            "eia": eia.lookup(activity, {"capacity_kwp": capacity_kwp or None}, governorate), "eia_fields": sorted(eia.FIELDS)}


@app.get("/api/location-screen")
def api_location_screen(lat: float, lon: float):
    """What the mapped layers show at a map pin. Findings only, never a result."""
    return location_screen.screen(lat, lon)


@app.put("/api/admin/layers/{name}")
async def api_store_layer(name: str, request: Request):
    """Operator only: load a map layer onto this site without putting it in the repository.
    Off (404) unless ISHARA_ADMIN_TOKEN is set; the caller must send the same value."""
    token = os.environ.get("ISHARA_ADMIN_TOKEN", "")
    if not token or not hmac.compare_digest(request.headers.get("x-admin-token", ""), token):
        raise HTTPException(status_code=404)
    raw = await request.body()
    if len(raw) > 3_000_000:
        raise HTTPException(status_code=413)
    try:
        return location_screen.store(name, raw)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/suppliers", response_class=HTMLResponse)
def suppliers_page(request: Request):
    """The supplier register as borrowers and banks see it. Example suppliers only."""
    acts = load_activities()
    rows = [{**s, "products": [{**p, "activity": acts.get(p["activity_id"]),
                                "questions": [next((f.label for f in acts[p["activity_id"]].inputs if f.key == k), k)
                                              for k in p["answers"]]} for p in s["products"] if p["activity_id"] in acts]}
            for s in suppliers.DATA["suppliers"]]
    if features.MVP:                       # only the suppliers of the three loan types shown
        rows = [{**s, "products": [p for p in s["products"] if p["activity_id"] in LINES]} for s in rows]
        rows = [s for s in rows if s["products"]]
    return templates.TemplateResponse(request, "suppliers.html", {"suppliers": rows, "lines": LINES,
                                      "joined": request.query_params.get("joined") == "1",
                                      "join_err": request.query_params.get("join_err") == "1"})


JOIN_TYPES = ["Electric cars", "Solar PV", "Energy-saving equipment", "Something else"]


@app.post("/suppliers/join")
async def suppliers_join(request: Request):
    """'Onboard your supplier': a short form. We store it and contact the supplier; nothing is listed until
    the supplier has given us its documents and agreed to be listed."""
    form = await request.form()
    lead = {k: (form.get(k) or "").strip()[:120] for k in ("company", "person", "phone", "email", "city", "note")}
    lead["sells"] = [x for x in form.getlist("sells") if x in JOIN_TYPES]
    lead["by"] = "supplier" if form.get("by") == "supplier" else "customer"
    if not lead["company"] or not (lead["phone"] or lead["email"]):
        return RedirectResponse("/suppliers?join_err=1#join", status_code=303)
    lead["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ws.set_setting("supplier_leads", (ws.get_setting("supplier_leads") or []) + [lead])
    return RedirectResponse("/suppliers?joined=1#join", status_code=303)


@app.get("/start", response_class=HTMLResponse)
def start(request: Request):
    return _start_page(request, None)


def _start_page(request: Request, bank: dict | None, borrower: bool = False):
    """TurboTax-style guided screening: borrower first, then purpose, then activity.

    With a bank (its public link), the borrower fills it in: no loan reference, no CBJ
    sector, and bank-side checks (KYC / E&S) are left to the officer.
    """
    from .i18n import AR
    lang = request.cookies.get("lang", "en")
    guided, catalogue = visible_activities()
    order = [a.id for a in guided] + [a.id for v in catalogue.values() for a in v]
    acts = load_activities()
    auto = []
    for x in EXPLAIN["auto"]:                    # "@green" = the answers the Green criterion accepts
        if x["activity"] not in acts:
            continue
        when = {k: (next(c.value for c in acts[x["activity"]].criteria if c.field == k and c.on_fail == "amber")
                    if v == "@green" else v) for k, v in x["when"].items()}
        auto.append({**x, "when": when})
    payload = {
        "lang": lang, "t": AR if lang == "ar" else {}, "today": date.today().isoformat(),
        "sections": CBJ_SECTIONS, "governorates": GOVERNORATES, "order": order, "biz_sectors": cbj.BUSINESS,
        "purposes": [p for p in PURPOSES if all(i in acts for i in p.get("suggest", []))] ,
        "activities": {i: {
            "name": acts[i].name, "name_ar": acts[i].name_ar, "sector": acts[i].sector, "tier": acts[i].tier,
            "description": acts[i].description, "criteria_text": acts[i].criteria_text,
            "source_ref": acts[i].source_ref, "needs_pdf_table": i in PDF_TABLE_IDS,
            "bank_side": [f.key for f in acts[i].inputs if borrower and f.key in BANK_SIDE_FIELDS],
            "inputs": sorted([f.model_dump() | rule_ref(acts[i], f.key) for f in asked(acts[i])
                              if not (borrower and f.key in BANK_SIDE_FIELDS)], key=_stage)} for i in order},
        "suppliers": {i: [p for p in suppliers.products(i)
                          if set(p["answers"]) <= {f.key for f in acts[i].inputs}] for i in order if suppliers.products(i)},
        "explain": EXPLAIN["questions"], "auto": auto, "cards": EXPLAIN["cards"],
        "guided": [i for i in EXPLAIN["cards"] if i in acts] + [a.id for a in guided if a.id not in EXPLAIN["cards"]],
        "borrower": borrower, "mvp": features.MVP,
        "live": [i for i in LINES if i in acts] if features.MVP else None, "draft": DRAFT_ACTIVITIES, "business_only": BUSINESS_ONLY,
        "declared": sorted({f.key for i in order for f in acts[i].inputs if es.source_of(f.key) in es.DECLARED} - ASKED_EVEN_WITH_SUPPLIER),
        "start": request.query_params.get("activity") if request.query_params.get("activity") in LINES else None,
        "bank": {"slug": bank["slug"], "name": bank["name"]} if bank else None,
        "banks": [{"slug": k, "name": v["name"], "name_ar": v.get("name_ar"), "tagline": v["tagline"],
                   "logo": templates.env.from_string('{% from "_logo.html" import logo %}{{ logo(b, 40) }}').render(b=v)}
                  for k, v in BANKS.items()] if False else [],   # marketplace: no bank picked up front
    }
    return templates.TemplateResponse(request, "wizard.html", {"payload": payload, "bank": bank})


@app.get("/apply", response_class=HTMLResponse)
def apply(request: Request):
    """The one Ishara link: the SME answers, gets a green score, then compares banks' green offers."""
    return _start_page(request, None, borrower=True)


@app.get("/b/{slug}/start", response_class=HTMLResponse)
def bank_start(request: Request, slug: str):
    return _start_page(request, _bank(slug), borrower=True)


@app.post("/submit")
async def submit(request: Request):
    form = await request.form()
    purpose_type = form.get("purpose_type", "asset")
    act = scoped(form.get("activity_id") or "", form.get("borrower_type") or "") if purpose_type == "asset" else None
    answers = {}
    if act:
        for f in act.inputs:
            v = form.get("a_" + f.key)
            if f.type == "boolean":
                v = {"yes": True, "no": False}.get(v)
            answers[f.key] = v if v not in ("", None) else None
        # Borrower profile and the supplier product record used; neither is a rule input.
        if form.get("employees") and form.get("borrower_type") != "individual":
            answers[safeguards.ANSWER_KEY] = form.get("employees")
        prod = suppliers.product(form.get("supplier_product"))
        if prod and prod["activity_id"] == act.id:
            answers[suppliers.ANSWER_KEY] = prod["id"]
        if form.get("declare") == "1" and prod and form.get("one_declaration") == "1":
            answers = fill_declared(act, answers, _pin(form.get("lat"), form.get("lon")))
        if form.get("declare") == "1":      # the borrower's named, dated declaration for the lines no document proves
            decl = es.make_declaration(act, answers, form.get("borrower_name") or "")
            if decl:
                answers[es.DECLARATION_KEY] = decl
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    if cbj_section and not any(x["sector"] == cbj_sector and x["section"] == cbj_section for x in CBJ_SECTIONS):
        cbj_section = ""                                     # only the CBJ's own sub-rows (Annex 2, Template 1 column B)
    if form.get("borrower") == "1" and form.get("borrower_type") == "sme" and cbj_sector not in cbj.BUSINESS:
        cbj_sector, cbj_section = "", ""
    if form.get("borrower") == "1" and not cbj_sector:      # borrower link: placed in the CBJ's sector list
        cbj_sector = cbj.sector_for(form.get("borrower_type") or "", act.id if act else None, form.get("cbj2_sector")) or ""
    bank = _bank(form["bank"]) if form.get("bank") else None
    market = not bank and form.get("borrower") == "1"
    # The reference is always generated, never typed: the bank's prefix, or MG for the open link.
    ref_bank = bank or (None if market else staff_bank(request))
    bank_ref = apps.new_ref(ref_bank["ref_prefix"] if ref_bank else "MG")
    loan = LoanRequest(
        bank_ref=bank_ref, borrower_name=form["borrower_name"], borrower_type=form["borrower_type"],
        activity_id=act.id if act else None, purpose_type=purpose_type if act or purpose_type != "asset" else "unknown",
        cbj_sector=cbj_sector or None, cbj_section=cbj_section or None, governorate=form.get("governorate") or None,
        amount_jod=float(form["amount_jod"]),
        eligible_amount_jod=float(form["eligible_amount_jod"]) if form.get("eligible_amount_jod") else None,
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None, answers=answers,
        asset_id=(form.get("asset_id") or "").strip()[:60] or None,
    )
    res = screen(loan)
    if bank or market:
        token = ws.new_token()
        loan_id = db.save(loan, res, {"bank": bank["slug"] if bank else None, "channel": "borrower_link",
                                      "sme_token": token})
        quote = form.get("quote")
        if quote is not None and getattr(quote, "filename", ""):
            data = await quote.read()
            ctype = (quote.content_type or "").lower()
            if ctype in ALLOWED_UPLOADS and len(data) <= MAX_UPLOAD:
                db.add_upload(loan_id, quote_key(act, res), Path(quote.filename).name[:120], ctype, data)
        if market:
            db.update_meta(loan_id, app=loan_id)
        pin = _pin(form.get("lat"), form.get("lon"))
        if pin:
            db.update_meta(loan_id, pin=pin)
        district = form.get("district") or ""
        if district in GOVERNORATES.get(form.get("governorate") or "", []):
            db.update_meta(loan_id, district=district)
        r = RedirectResponse(f"/b/{bank['slug']}/loan/{loan_id}" if bank else f"/my/{loan_id}", status_code=303)
        r.set_cookie(f"sme_{loan_id}", token, max_age=3600 * 24 * 90, httponly=True, samesite="lax")
        return r
    return RedirectResponse(f"/loan/{db.save(loan, res, {'bank': staff_bank(request)['slug'], 'channel': 'officer'})}",
                            status_code=303)


def sme_ok(request: Request, loan_id: int, meta: dict) -> bool:
    """SME access without an account: the browser that applied, or one that entered the one-time code."""
    tok = meta.get("sme_token")
    return bool(tok) and request.cookies.get(f"sme_{loan_id}") == tok


def quote_key(act, res) -> str:
    """The document a supplier/dealer/contractor quote proves, for this activity."""
    from .evidence import documents
    for d in documents(act, res, {}):
        if "quotation" in d.label.lower():
            return d.key
    return "supplier-quotation"


def staff_bank(request: Request, lock: str | None = None) -> dict:
    """Demo role switcher: which bank workspace (no login in the demo; production = bank SSO)."""
    u = ws.get_user(request.query_params.get("user"))
    slug = lock or (u["bank"] if u else None) or request.query_params.get("bank") \
        or request.cookies.get("staff_bank") or next(iter(BANKS))
    return _bank(slug if slug in BANKS else next(iter(BANKS)))


def staff_user(request: Request, bank: dict | None = None) -> dict:
    """Current demo user of that bank: ?user= switch, else cookie, else its first loan officer."""
    bank = bank or staff_bank(request)
    for uid in (request.query_params.get("user"), request.cookies.get("staff_user")):
        u = ws.get_user(uid)
        if u and u["bank"] == bank["slug"]:
            return u
    us = ws.users(bank["slug"])
    pick = next((u for u in us if u["role"] == "admin"), us[0] if us else None)
    return ws.get_user(pick["id"]) if pick else {"id": 0, "bank": bank["slug"], "name": "Demo user",
                                                 "role": "admin", "role_label": "Admin"}


def can(user: dict, action: str) -> bool:
    return action in ws.CAN.get(user["role"], set())


def _staff(request: Request, name: str, ctx: dict, lock: str | None = None):
    sb = staff_bank(request, lock)
    su = staff_user(request, sb)
    r = templates.TemplateResponse(request, name, {
        **ctx, "staff_bank": sb, "staff_user": su, "mode": view_mode(sb), "SOURCE": SOURCE, "all_banks": BANKS, "bank_users": ws.users(sb["slug"]),
        "lock_bank": bool(lock), "can": lambda a: can(su, a), "TICKET": ws.TICKET})
    r.set_cookie("staff_bank", sb["slug"], max_age=3600 * 24 * 30)
    r.set_cookie("staff_user", str(su["id"]), max_age=3600 * 24 * 30)
    return r


def view_mode(sb: dict) -> str:
    """Which bank view to show. In the MVP demo every bank works as lead generation; the bank's
    choice of API or both is saved in Settings and applies once the connection is built."""
    return "leads" if features.MVP else sb["integration"]


# Where a file came from: the borrower link, the branch, or the bank's own loan system.
SOURCE = {"borrower_link": "Borrower link", "officer": "Walk-in", "api": "Loan system"}


def _deny(request: Request, what: str):
    return _staff(request, "denied.html", {"what": what})

# Grid emission factor: env var overrides the draft value in data/parameters.json.
_PARAMS = json.loads((BASE / "data" / "parameters.json").read_text(encoding="utf-8"))
_EF = _PARAMS["grid_ef_kg_per_kwh"]
GRID_EF = os.environ.get("GRID_EF_KG_PER_KWH") or _EF["value"]
GRID_EF_SOURCE = os.environ.get("GRID_EF_SOURCE") or (
    f"{_EF['verification']['status'].upper()}: {_EF['source_ref']}")


PV_YIELD = _PARAMS["pv_yield_kwh_per_kwp_year"]
NO_IMPACT = {
    "transport.passenger_vehicles": "Not estimated. Enter the distance driven a year to get an estimate. A Jordan average distance was Not found.",
    "transport.road_freight": "Not estimated. It needs the distance and load a year; neither is asked.",
}


def impact(loan: LoanRequest) -> dict:
    """Estimated energy and emissions a year. An estimate for the bank's own reporting; Template 3 asks for none."""
    a = loan.answers
    if a.get("annual_km") and str(a.get("powertrain") or "").startswith("Battery electric") and GRID_EF:
        try:      # electric car: petrol not burned, minus the grid electricity used to charge
            km = float(a["annual_km"])
            base = float(_PARAMS["car_baseline_kwh_per_km"]["value"]) * 3.6 * float(_PARAMS["petrol_co2_g_per_mj"]["value"])   # g CO2 per km
            ev = _PARAMS["bev_kwh_per_km"]
            lo = km * (base - float(ev["high"]) * float(GRID_EF) * 1000) / 1e6
            hi = km * (base - float(ev["low"]) * float(GRID_EF) * 1000) / 1e6
            return {"car": True, "km": km, "tco2e": round((lo + hi) / 2, 1), "tco2e_lo": round(lo, 1), "tco2e_hi": round(hi, 1),
                    "litres": round(km * float(_PARAMS["car_baseline_l_per_100km"]["value"]) / 100),
                    "charge_lo": round(km * float(ev["low"])), "charge_hi": round(km * float(ev["high"])),
                    "base_g": round(base), "ev_lo": ev["low"] * 100, "ev_hi": ev["high"] * 100, "ef": float(GRID_EF), "ef_source": GRID_EF_SOURCE,
                    "sources": [_PARAMS["car_baseline_kwh_per_km"]["source_ref"], _PARAMS["petrol_co2_g_per_mj"]["source_ref"], ev["source_ref"]]}
        except (TypeError, ValueError):
            pass
    basis = "From the quotation"
    kwh = a.get("annual_generation_kwh") or a.get("annual_saving_kwh")
    if not kwh and a.get("baseline_kwh") and a.get("energy_reduction_pct"):
        kwh = float(a["baseline_kwh"]) * float(a["energy_reduction_pct"]) / 100
        basis = "Baseline use x the reduction on the energy assessment"
    if not kwh and a.get("power_before_kw") and a.get("power_after_kw") and a.get("hours_per_year"):
        try:
            cut = float(a["power_before_kw"]) - float(a["power_after_kw"])
            if cut > 0:
                kwh = cut * float(a["hours_per_year"])
                basis = f"Estimate: {cut:g} kW less power x {float(a['hours_per_year']):,.0f} hours a year, as stated by the borrower"
        except (TypeError, ValueError):
            kwh = None
    kwp = a.get("capacity_kwp")
    if not kwh and kwp not in (None, ""):
        try:
            kwh = float(kwp) * float(PV_YIELD["value"])
            basis = f"Estimate: {float(kwp):g} kWp x {PV_YIELD['value']:,} kWh per kWp a year (Jordan average)"
        except (TypeError, ValueError):
            kwh = None
    if not kwh:
        return {}
    out = {"kwh": float(kwh), "basis": basis}
    if basis.startswith("Estimate") and "kWp" in basis:
        out["yield_source"] = PV_YIELD["source_ref"]
    try:
        if kwp not in (None, "") and basis == "From the quotation" and a.get("annual_generation_kwh"):
            out["per_kwp"] = round(float(kwh) / float(kwp))
            out["yield_avg"] = PV_YIELD["value"]
            out["yield_source"] = PV_YIELD["source_ref"]
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    if GRID_EF:
        out["tco2e"] = round(float(kwh) * float(GRID_EF) / 1000, 1)
        out["ef"] = float(GRID_EF)
        out["ef_source"] = GRID_EF_SOURCE
    return out


templates.env.globals["SAVINGS_FIELDS"] = savings.FIELDS
templates.env.globals["savings_of"] = lambda loan: savings.compute(loan, impact(loan))


@app.get("/lang/{code}")
def set_lang(code: str, request: Request):
    r = RedirectResponse(request.headers.get("referer") or "/", status_code=303)
    r.set_cookie("lang", "ar" if code == "ar" else "en", max_age=3600 * 24 * 365)
    return r


@app.get("/healthz")
def healthz():
    return {"ok": True, "activities": len(load_activities())}


# The two activities that are live in the demo. Every other activity is shown as "Coming soon".
LIVE_ACTIVITIES = ["transport.passenger_vehicles", "energy.solar_pv", "construction.ee_equipment"]   # equipment live on Suf's card of 22 Dec 2026
# Shown and clickable, marked "Draft, not yet offered": rule text open points listed in guide v5, section 3.
DRAFT_ACTIVITIES = ["transport.road_freight"]
# Facts the one declaration does not cover, so they stay asked on the registered-supplier route: what the trucks
# carry (fossil fuels = Red, JNGT p.105) and the fleet's age against the national renewal target (Amber, p.105).
ASKED_EVEN_WITH_SUPPLIER = {"fossil_cargo", "fleet_age_target",
                            "annual_km", "power_before_kw", "power_after_kw", "hours_per_year"}   # impact only: the supplier cannot know them
# Business borrowers only: not offered to individuals or households (Suf, 21 Dec 2026).
BUSINESS_ONLY = ["transport.road_freight"]
LINES = LIVE_ACTIVITIES + DRAFT_ACTIVITIES

# Home page: one block per live activity. Each shows the same five plain steps, and every step opens
# the screen where it happens, on one ready example followed from the borrower to the bank.
# cases: (key, pill class, result label, title). The first case is the one the steps follow.
HOME_ACTIVITIES = [
    {"id": "transport.passenger_vehicles", "icon": "car", "title": "Electric car loan", "product": "masar-bev-new",
     "blurb": "A new battery electric car for a household or a business.",
     "pick": "An electric car, picked from a short list. No taxonomy wording to read.",
     "supplier": "The dealer's product record answers the vehicle questions: category, powertrain, new, type approval and battery take-back.",
     "cases": [("ev", "green", "Green", "New electric car"),
               ("red", "red", "Red", "Hybrid car"),
               ("evidence", "insufficient_information", "Requiring further evidence", "Used electric car")]},
    {"id": "energy.solar_pv", "icon": "sun", "title": "Solar PV loan", "product": "shams-pv-grid",
     "blurb": "Rooftop solar panels for a workshop, a shop or a home.",
     "pick": "Solar panels, picked from a short list. No taxonomy wording to read.",
     "supplier": "The installer's product record answers the technical questions about the panels and the system.",
     "cases": [("green", "green", "Green", "Rooftop solar for a workshop"),
               ("factory", "green", "Green", "Factory rooftop solar, 250 kWp"),
              ("motors", "green", "Green", "Factory motors and variable-speed drives"),
               ("wait", "amber plain", "Waiting for the grid approval", "Rooftop solar, grid approval to come")]},
]
# Kept for the tests and the walkthrough script: every ready case, including ones not shown on the home page.
DEMO_CASES = [("green", "green", "Green", "Rooftop solar for a workshop"),
              ("kba", "green", "Green", "Ground-mounted solar inside a Key Biodiversity Area"),
              ("ev", "green", "Green", "New electric car"),
              ("wait", "amber plain", "Waiting for the grid approval", "Rooftop solar, grid approval to come"),
              ("fleet", "green", "Green", "Electric light truck for a delivery firm"),
              ("factory", "green", "Green", "Factory rooftop solar, 250 kWp"),
              ("amber", "amber", "Amber", "Clinic building retrofit"),
              ("red", "red", "Red", "Hybrid car"),
              ("evidence", "insufficient_information", "Requiring further evidence", "Used electric car")]


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    """Home is for borrowers only: the two live activities, each with its whole workflow. Banks use the top tab."""
    from .demo import ready_case
    acts, soon = load_activities(), []
    guided, catalogue = visible_activities()
    n_all = len(guided) + sum(len(v) for v in catalogue.values())      # same count as the wizard's list
    blocks = [{**h, "cases": [c for c in h["cases"] if ready_case(c[0])]} for h in HOME_ACTIVITIES if h["id"] in acts]
    for i, c in EXPLAIN["cards"].items():
        if i in acts and i not in LIVE_ACTIVITIES:
            soon.append(c)
    lines = [{"id": i, "card": EXPLAIN["cards"].get(i, {}), "draft": i in DRAFT_ACTIVITIES,
              "icon": {"transport.passenger_vehicles": "automobile", "energy.solar_pv": "sun", "transport.road_freight": "delivery_truck"}.get(i, "light_bulb"),
              "need": {"transport.passenger_vehicles": "A quotation from the dealer. The dealer's documents are on file.",
                       "energy.solar_pv": "A quotation from the installer. The installer gives you the grid approval to upload.",
                       "construction.ee_equipment": "A quotation with model numbers. The supplier's documents are on file.",
                       "transport.road_freight": "A quotation from the truck dealer. For businesses only. Not offered yet."}[i]}
             for i in LINES if i in acts]
    soon = [c for c in soon if c not in [EXPLAIN["cards"].get(i) for i in DRAFT_ACTIVITIES]]
    return templates.TemplateResponse(request, "home.html", {
        "lines": lines, "blocks": blocks, "soon": soon, "n_other": n_all - len(LINES) - len(soon), "mine": my_apps(request)})


@app.get("/demo/case/{key}/{side}")
def demo_case(key: str, side: str):
    """Open a ready demo case as the borrower sees it, or as the bank sees it. Example data only."""
    from .demo import ready_case
    got = ready_case(key)
    if not got or side not in ("user", "bank", "report", "myreport"):
        raise HTTPException(404)
    loan, _res, meta = got
    if side in ("user", "myreport"):
        r = RedirectResponse(f"/my/{loan.id}" + ("/report" if side == "myreport" else ""), status_code=303)
        r.set_cookie(f"sme_{loan.id}", meta["sme_token"], max_age=3600 * 24 * 90, httponly=True, samesite="lax")
        return r
    target = loan.id
    if not meta.get("sent_at"):      # Red is never sent from the borrower side: show the same request made at the branch
        target = next((l.id for l, _, _ in db.all_files() if l.bank_ref == "DEMO-05"), loan.id)
    r = RedirectResponse(f"/loan/{target}" + ("/report" if side == "report" else ""), status_code=303)
    r.set_cookie("staff_bank", "demo-bank", max_age=3600 * 24 * 30)
    r.delete_cookie("staff_user")
    return r


def my_apps(request: Request) -> list[dict]:
    """Applications started in this browser (no account: one cookie per application)."""
    out = []
    for loan, res, meta in db.all_files():
        if meta.get("app") == loan.id and sme_ok(request, loan.id, meta):
            out.append({"loan": loan, "res": res, "act": activity_of(res),
                        "n_banks": len(apps.sent(loan.id))})
    return out


@app.get("/users", response_class=HTMLResponse)
def users_home(request: Request):
    """The home page is the users page."""
    return RedirectResponse("/", status_code=303)


@app.get("/banks")
def banks_home():
    return RedirectResponse("/dashboard", status_code=303)


def _my(request: Request, aid: int):
    rows = apps.files(aid)
    if not rows or rows[0][2].get("app") != aid:
        raise HTTPException(404)
    if not sme_ok(request, aid, rows[0][2]):
        return None
    return rows


def open_questions(act, res) -> list:
    """Questions the SME left open that a green check is still waiting on."""
    if not act:
        return []
    fields = {c.id: c.field for c in act.criteria}
    # only answers that are missing: an answer the text does not decide is not an open question
    want = {r.field or fields.get(r.criterion_id) for r in res.results
            if r.passed is None and r.message.startswith("Answer missing")}
    return [f for f in asked(act) if f.key in want]


@app.get("/my/{aid}", response_class=HTMLResponse)
def my_dashboard(request: Request, aid: int):
    """The SME's dashboard: score, what is still needed, and every bank the application is with."""
    rows = _my(request, aid)
    if rows is None:
        return RedirectResponse("/track", status_code=303)
    loan, res, meta = rows[0]
    act = activity_of(res)
    st = _state(loan.id, res, meta)
    ups = db.uploads_for(loan.id)
    with_bank, have = [], set()
    for l, r, m in rows:
        if not (m.get("bank") and m.get("sent_at")):
            continue
        s2 = _state(l.id, r, m)
        tk = ticket_of(m)
        docs = [d for d in s2.docs if d.source != "bank"]
        with_bank.append({"bank": _bank(m["bank"]), "offer": offer_for(_bank(m["bank"]), r.activity_id), "ticket": tk,
                          "status": ws.SME_STATUS[tk], "n_docs": len(docs), "n_checked": sum(1 for d in docs if d.checked),
                          "sent_at": m["sent_at"][:10]})
        have.add(m["bank"])
    checked_any = {}
    for l, r, m in rows:
        for d in _state(l.id, r, m).docs:
            checked_any[d.key] = checked_any.get(d.key, False) or d.checked
    docs = [{"d": d, "ups": ups.get(d.key, []), "checked": checked_any.get(d.key, False)}
            for d in st.docs if d.source != "bank"]
    ok = st.potential in ("green", "amber") or st.status == "unknown"   # the bank settles "requiring further evidence"
    supplier_led = bool(suppliers.filled(loan.answers, res.activity_id)[0])
    # MVP: the bank confirms bank-side lines; with a registered installer, the installer obtains the grid approval (guide v5)
    qs = [f for f in open_questions(act, res) if not (features.MVP and f.key in BANK_SIDE_FIELDS)
          and not (supplier_led and f.key == "grid_permit")]
    todo = len(qs) + sum(1 for x in docs if not x["ups"] and not x["checked"]) + (0 if with_bank or not ok or features.MVP else 1)
    try:      # the same measures the bank sees in Annex B, for the borrower to pass on to the supplier
        rep = loan_report.build(loan, res, act, st, aligned_amount(loan, res), meta.get("mss_held", []), ups, meta)
        steps = [{"what": c["action"], "why": c["name"], "lvl": c["title"], "gets": c["receives"]} for c in rep.get("climate") or [] if c.get("asked")]
        steps += [{"what": m["measure"], "why": m["finding"], "gets": m["receives"], "first": m.get("before_approval")}
                  for m in (rep.get("measures") or {}).get("other") or [] if m.get("who") != "-"]
    except Exception:
        steps = []
    return templates.TemplateResponse(request, "my.html", {
        "aid": aid, "steps": steps if res.verdict.value != "red" else [], "loan": loan, "res": res, "act": act, "state": st, "meta": meta, "card": sme_card(act, res, st), "hide_q": {"grid_permit"} if supplier_led else set(),
        "tips": suggestions(loan, res), "with_bank": with_bank, "ok": ok, "todo": todo,
        "more": [o for o in matching_offers(res.activity_id) if o["bank"]["slug"] not in have] if ok and res.activity_id not in DRAFT_ACTIVITIES else [],
        "draft": res.activity_id in DRAFT_ACTIVITIES,
        "questions": qs, "docs": docs, "need": request.query_params.get("need"),
        "err": request.query_params.get("err"), "impact": impact(loan), "BANK_SIDE": BANK_SIDE_FIELDS,
        "undeclared": [f for f in (act.inputs if act else []) if f.key in es.undeclared(act, loan.answers)] if res.verdict.value != "red" else [],
        "declaration": (loan.answers or {}).get(es.DECLARATION_KEY), "declaration_text": es.DECLARATION_TEXT,
        "governorates": list(GOVERNORATES), "ups": ups,
        "sup": suppliers.filled(loan.answers, res.activity_id)[0],
    })


@app.post("/my/{aid}/send")
async def my_send(request: Request, aid: int):
    """Send the application to one or several banks at once."""
    rows = _my(request, aid)
    if rows is None:
        raise HTTPException(404)
    form = await request.form()
    slugs = [s for s in form.getlist("bank") if s in BANKS]
    if rows[0][1].activity_id in DRAFT_ACTIVITIES:          # draft loan type: shown for review, never sent
        return RedirectResponse(f"/my/{aid}", status_code=303)
    contact = (form.get("contact") or "").strip()[:80] or rows[0][2].get("sme_contact") or ""
    if not slugs or not contact:
        return RedirectResponse(f"/my/{aid}?need=1#offers", status_code=303)
    apps.send(aid, slugs, contact)
    return RedirectResponse(f"/my/{aid}#banks", status_code=303)


@app.post("/my/{aid}/answers")
async def my_answers(request: Request, aid: int):
    rows = _my(request, aid)
    if rows is None:
        raise HTTPException(404)
    loan, res, _ = rows[0]
    act = activity_of(res)
    form = await request.form()
    changes = {}
    for f in open_questions(act, res):
        v = form.get("a_" + f.key)
        if f.type == "boolean":
            v = {"yes": True, "no": False}.get(v)
        if v not in ("", None):
            changes[f.key] = v
    if changes:
        apps.answer(aid, changes)
    return RedirectResponse(f"/my/{aid}#todo", status_code=303)


@app.post("/my/{aid}/savings")
async def my_savings(request: Request, aid: int):
    """The borrower adds prices from the bills, the offer's rate and tenor, and any output gain.
    Kept in the answers of every bank copy; none of these keys is a JNGT criterion."""
    rows = _my(request, aid)
    if rows is None:
        raise HTTPException(404)
    form = await request.form()
    changes = savings.clean(dict(form))
    if changes:
        apps.answer(aid, changes)
    return RedirectResponse(f"/my/{aid}#savings", status_code=303)


@app.post("/my/{aid}/declare")
async def my_declare(request: Request, aid: int):
    """The borrower confirms, by name, the answers that rest on their own word. Kept with every bank copy."""
    rows = _my(request, aid)
    if rows is None:
        raise HTTPException(404)
    loan, res, _ = rows[0]
    form = await request.form()
    decl = es.make_declaration(activity_of(res), loan.answers or {}, form.get("name") or "") if form.get("declare") == "1" else None
    if decl:
        apps.answer(aid, {es.DECLARATION_KEY: decl})
    return RedirectResponse(f"/my/{aid}#declare", status_code=303)


@app.post("/my/{aid}/docs")
async def my_docs(request: Request, aid: int):
    rows = _my(request, aid)
    if rows is None:
        raise HTTPException(404)
    form = await request.form()
    f, key = form.get("file"), (form.get("doc_key") or "")[:60]
    if not f or not getattr(f, "filename", ""):
        return RedirectResponse(f"/my/{aid}?err=file#docs", status_code=303)
    data = await f.read()
    ctype = (f.content_type or "").lower()
    if ctype not in ALLOWED_UPLOADS or len(data) > MAX_UPLOAD:
        return RedirectResponse(f"/my/{aid}?err=file#docs", status_code=303)
    apps.upload(aid, key, Path(f.filename).name[:120], ctype, data)
    if key == _grid_doc_key() and rows[0][1].activity_id == "energy.solar_pv":
        apps.answer(aid, {"grid_permit": True})          # Waiting -> Ready; only the bank sets Confirmed
    return RedirectResponse(f"/my/{aid}#docs", status_code=303)


def _grid_doc_key() -> str:
    from .evidence import DOCS
    return doc_key(DOCS["grid_permit"][0])


# ---------------------------------------------------------------------------------------------------------
# Three statuses for every document, the same words on the borrower page, the supplier page and the bank file
# (guide v5): Ready = in the package; Waiting = expected later; Confirmed = the bank has checked it.
def _pin(lat, lon) -> dict | None:
    """A map pin inside Jordan's bounding box, or None."""
    try:
        la, lo = round(float(lat), 5), round(float(lon), 5)
    except (TypeError, ValueError):
        return None
    return {"lat": la, "lon": lo} if 29.0 <= la <= 33.5 and 34.8 <= lo <= 39.4 else None


def doc_status(loan, res, d, ups: dict) -> str:
    if d.checked:
        return "Confirmed"
    if d.source == "bank":                       # the bank's own file (KYC, safeguards): nothing to wait for
        return "Bank's own file"
    if es.DECLARATION_KEY in (loan.answers or {}) and "declaration" in d.label.lower():
        return "Ready"
    if ups.get(d.key) or d.key in loan_report.supplier_doc_keys(loan, res):
        return "Ready"
    return "Waiting"


templates.env.globals["doc_status"] = doc_status
templates.env.globals["STATUS_CSS"] = {"Ready": "green plain", "Waiting": "amber plain", "Confirmed": "green", "Bank's own file": "plain"}


def pin_findings(meta: dict) -> dict | None:
    """What the map layers show at the pin. Information for the bank, never a pass or a fail."""
    pin = (meta or {}).get("pin")
    if not pin:
        return None
    try:
        got = location_screen.screen(pin["lat"], pin["lon"])
    except Exception:
        return {"pin": pin, "findings": [], "loaded": False}
    loaded = got.get("biodiversity", {}).get("loaded", True) is not False
    return {"pin": pin, "findings": got.get("findings", []), "loaded": loaded}


templates.env.globals["pin_findings"] = pin_findings


def fill_declared(act, answers: dict, pin: dict | None) -> dict:
    """With one declaration the borrower confirms every line no document proves: climate risks considered, and
    environmental, water and waste law respected. The tool words it; the borrower confirms it (guide v5, step 3).
    sensitive_area follows the signed ruling of 20 Dec: rooftop, or no map finding = "No"; ground-mounted with a
    finding stays open so an assessment is asked for (Box 4-7, p.20). Draft method, not JNGT text."""
    answers = dict(answers)
    for f in act.inputs:
        if answers.get(f.key) not in (None, "") or es.source_of(f.key) not in es.DECLARED or f.key in ASKED_EVEN_WITH_SUPPLIER:
            continue
        if f.type == "boolean":
            answers[f.key] = True
        elif f.key == "sensitive_area":
            flagged = bool(pin and (pin_findings({"pin": pin}) or {}).get("findings"))
            rooftop = str(answers.get("mounting") or "").startswith("On or adjacent")
            answers[f.key] = "No" if rooftop or not flagged else None
    return answers


WF_SIDES = ("sme", "bank")


def _wf_id(request: Request) -> int | None:
    try:
        return int(request.cookies.get("wf_loan") or 0) or None
    except ValueError:
        return None


@app.get("/signin", response_class=HTMLResponse)
def signin(request: Request):
    """Demo sign-in for bank staff: pick the bank and the user. No password in the demo; a live bank uses its own sign-in."""
    if request.cookies.get("staff_in") and "switch" not in request.query_params:
        return RedirectResponse("/dashboard", status_code=303)
    banks = [{"slug": slug, "bank": _bank(slug), "users": ws.users(slug)} for slug in BANKS]
    return templates.TemplateResponse(request, "signin.html", {
        "banks": banks, "cur_bank": request.cookies.get("staff_bank"), "cur_user": request.cookies.get("staff_user")})


@app.get("/signin/go")
def signin_go(request: Request, bank: str = "", user: str = ""):
    slug = bank if bank in BANKS else next(iter(BANKS))
    r = RedirectResponse("/dashboard", status_code=303)
    r.set_cookie("staff_bank", slug, max_age=3600 * 24 * 30)
    u = ws.get_user(user)
    if u and u["bank"] == slug:
        r.set_cookie("staff_user", str(u["id"]), max_age=3600 * 24 * 30)
    else:
        r.delete_cookie("staff_user")
    r.set_cookie("staff_in", "1", max_age=3600 * 24 * 30)
    return r


@app.get("/how", response_class=HTMLResponse)
def how_page(request: Request):
    """One page: what a borrower, a supplier and a bank each do, five steps each."""
    return templates.TemplateResponse(request, "how.html", {})


@app.get("/faq", response_class=HTMLResponse)
def faq_page(request: Request):
    """Public questions and answers for banks and borrowers (text approved 23 Dec 2026)."""
    from . import faq
    return templates.TemplateResponse(request, "faq.html", {"faq_banks": faq.BANKS, "faq_borrowers": faq.BORROWERS})


@app.get("/workflow")
@app.get("/demo")
def workflow_home():
    return RedirectResponse("/workflow/sme", status_code=303)


@app.get("/workflow/{side}", response_class=HTMLResponse)
def workflow_page(request: Request, side: str):
    """The SME or the bank workflow, A to Z, over one live example request."""
    from . import workflow as wf
    if side not in WF_SIDES:
        raise HTTPException(404)
    x = wf.view(_wf_id(request))
    bank = _bank(x["meta"]["bank"]) if x and x["meta"].get("bank") else None
    return templates.TemplateResponse(request, "workflow.html", {
        "side": side, "x": x, "wbank": bank, "SME_STATUS": ws.SME_STATUS, "TICKET": ws.TICKET,
        "offers": matching_offers(x["res"].activity_id) if x else [],
        "impact": impact(x["loan"]) if x else {}, "reset": request.query_params.get("reset")})


@app.post("/workflow/new")
async def workflow_new(request: Request):
    from . import workflow as wf
    form = await request.form()
    side = form.get("side") if form.get("side") in WF_SIDES else "sme"
    loan_id, token = wf.create_example()
    r = RedirectResponse(f"/workflow/{side}", status_code=303)
    r.set_cookie("wf_loan", str(loan_id), max_age=3600 * 24 * 30, samesite="lax")
    r.set_cookie(f"sme_{loan_id}", token, max_age=3600 * 24 * 90, httponly=True, samesite="lax")
    return r


@app.post("/workflow/advance")
async def workflow_advance(request: Request):
    """Fill one step of the example with example data. Only ever touches a request marked as an example."""
    from . import workflow as wf
    form = await request.form()
    side = form.get("side") if form.get("side") in WF_SIDES else "sme"
    loan_id = _wf_id(request)
    if not wf.view(loan_id):
        return RedirectResponse(f"/workflow/{side}", status_code=303)
    for step in (form.get("step") or "").split(","):      # a bank step may need the SME steps before it
        if step in ("send", "upload", "verify", "signoff", "approve", "disburse"):
            wf.advance(loan_id, step, BANKS, matching_offers)
    r = RedirectResponse(f"/workflow/{side}#now", status_code=303)
    slug = db.get_meta(loan_id).get("bank")
    if slug:                                               # bank links open in that bank's workspace
        r.set_cookie("staff_bank", slug, max_age=3600 * 24 * 30)
        r.delete_cookie("staff_user")
    return r


@app.post("/demo/reset")
def demo_reset():
    """Delete everything and load the seeded cases again. Example data only: the database holds nothing else."""
    from .demo import seed_if_empty
    db.clear()
    fresh = seed_if_empty()
    ws.seed_users(BANKS)
    if fresh and os.environ.get("DEMO_BOOK", "1") != "0":
        from .demo_book import seed_book
        seed_book(BANKS)
        for n in range(0 if features.MVP else 3):
            api_file("basalt-bank", demo_api_loan(n))
        demo_bank_figures()
    r = RedirectResponse("/workflow/sme?reset=1", status_code=303)
    for k in ("staff_bank", "staff_user", "wf_loan"):
        r.delete_cookie(k)
    return r


@app.get("/cases", response_class=HTMLResponse)
def cases_page(request: Request):
    return home(request)


@app.get("/new", response_class=HTMLResponse)
def new_loan(request: Request):
    guided, catalogue = visible_activities()
    return templates.TemplateResponse(request, "triage.html", {
        "guided": guided, "catalogue": catalogue, "borrower_types": [b.value for b in BorrowerType],
        "today": date.today().isoformat(), "sections": CBJ_SECTIONS,
    })


@app.post("/new")
async def new_loan_submit(request: Request):
    form = await request.form()
    purpose = form.get("purpose_type", "asset")
    if purpose == "asset":
        act = form.get("activity_id")
        if not act or act not in load_activities():
            raise HTTPException(400, "Pick the JNGT activity the loan finances")
        return RedirectResponse(f"/screen/{act}", status_code=303)
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    loan = LoanRequest(
        bank_ref=apps.new_ref(staff_bank(request)["ref_prefix"]), borrower_name=form["borrower_name"],
        borrower_type=form["borrower_type"], purpose_type=purpose, cbj_sector=cbj_sector or None, cbj_section=cbj_section or None,
        amount_jod=float(form["amount_jod"]),
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None,
    )
    res = screen(loan)
    loan_id = db.save(loan, res, {"bank": staff_bank(request)["slug"], "channel": "officer"})
    return RedirectResponse(f"/loan/{loan_id}", status_code=303)


@app.get("/screen/{activity_id}", response_class=HTMLResponse)
def screen_form(request: Request, activity_id: str):
    act = load_activities().get(activity_id)
    if not act:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "screen.html", {
        "act": act, "borrower_types": [b.value for b in BorrowerType],
        "today": date.today().isoformat(), "sections": CBJ_SECTIONS,
    })


@app.post("/screen/{activity_id}")
async def screen_submit(request: Request, activity_id: str):
    form = await request.form()
    act = scoped(activity_id, form.get("borrower_type") or "")
    if not act:
        raise HTTPException(404)
    answers = {}
    for f in act.inputs:
        v = form.get(f.key)
        if f.type == "boolean":
            v = {"yes": True, "no": False}.get(v)  # unanswered -> None
        answers[f.key] = v if v not in ("", None) else None
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    loan = LoanRequest(
        bank_ref=apps.new_ref(staff_bank(request)["ref_prefix"]), borrower_name=form["borrower_name"],
        borrower_type=form["borrower_type"], activity_id=activity_id,
        cbj_sector=cbj_sector or None, cbj_section=cbj_section or None,
        amount_jod=float(form["amount_jod"]),
        eligible_amount_jod=float(form["eligible_amount_jod"]) if form.get("eligible_amount_jod") else None,
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None, answers=answers,
    )
    res = screen(loan)
    loan_id = db.save(loan, res, {"bank": staff_bank(request)["slug"], "channel": "officer"})
    return RedirectResponse(f"/loan/{loan_id}", status_code=303)


def api_file(slug: str, loan: LoanRequest) -> ScreeningResult:
    """A loan sent by the bank's own loan system: screened and kept as a file of that bank.
    The same reference sent again updates the file (new answers, new amount) instead of adding one."""
    from datetime import UTC, datetime
    res = screen(loan)
    for old, _, meta in db.all_files():
        if meta.get("bank") == slug and meta.get("channel") == "api" and old.bank_ref == loan.bank_ref:
            db.update_loan(old.id, loan, res)
            ws.log(slug, old.id, "Loan system", "api", "Screened again from the loan system")
            return res
    lid = db.save(loan, res, {"bank": slug, "channel": "api",
                              "sent_at": datetime.now(UTC).isoformat(timespec="seconds")})
    ws.log(slug, lid, "Loan system", "api", "Screened from the loan system")
    return res


@app.post("/api/screen", response_model=ScreeningResult)
def api_screen(loan: LoanRequest, bank: str | None = None, save: bool = False):
    """JSON API for the bank's loan system. Default: screen and return the three results, nothing
    saved. With ?bank=<slug>&save=true the loan is also kept as a file of that bank, so its
    documents can be verified and the green result signed off before it counts in Template 3."""
    try:
        if save:
            if bank not in BANKS:
                raise HTTPException(422, "Unknown bank")
            return api_file(bank, loan)
        return screen(loan)
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.post("/api/preview")
async def api_preview(request: Request):
    """The three results so far, while the questions are still being answered. Nothing is saved."""
    body = await request.json()
    try:
        loan = LoanRequest(bank_ref="-", borrower_name="-", amount_jod=1, borrower_type=body.get("borrower_type") or "sme",
                           activity_id=body.get("activity_id"), answers=body.get("answers") or {},
                           granted_on=date.fromisoformat(body.get("granted_on") or date.today().isoformat()))
        res = screen(loan)
    except (KeyError, ValueError):
        raise HTTPException(422, "Unknown activity or bad input")
    stop = next((r for r in res.results if r.passed is False), None)
    return {"rows": [{k: x[k] for k in ("title", "plain", "value", "css", "met", "total")} for x in three(res)],
            "stop": {"message": stop.message, "source": stop.source_ref} if stop else None,
            "amber_until": res.amber_until}


def doc_questions(act, res, state) -> dict[str, list]:
    """For each document, the questions still open that this document answers."""
    if not act:
        return {}
    by_field = {f.key: f for f in open_questions(act, res)}
    fields = {c.id: c.field for c in act.criteria}
    open_ids = {r.criterion_id: (r.field or fields.get(r.criterion_id)) for r in res.results if r.passed is None
                and r.message.startswith("Answer missing")}
    out: dict[str, list] = {}
    for d in state.docs:
        qs = [by_field[open_ids[c]] for c in d.criteria if open_ids.get(c) in by_field]
        if qs:
            out[d.key] = list({q.key: q for q in qs}.values())
    return out


@app.get("/loan/{loan_id}", response_class=HTMLResponse)
def loan_view(request: Request, loan_id: int):
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    loan, res = got
    act = activity_of(res)
    meta = db.get_meta(loan_id)
    st = _state(loan_id, res, meta)
    return _staff(request, "result.html", {
        "loan": loan, "res": res, "act": act, "impact": impact(loan), "grid_ef": GRID_EF,
        "doc_qs": doc_questions(act, res, st), "dups": [] if features.MVP else duplicates.find(loan, meta, db.all_files()),
        "state": st, "meta": meta, "tips": suggestions(loan, res),
        "home_bank": BANKS.get(meta.get("bank", "")), "uploads": db.uploads_for(loan_id),
        "ticket": ticket_of(meta), "log": ws.audit(loan_id=loan_id, limit=30),
        "parts": parts(loan, res), "green_jod": aligned_amount(loan, res), "line_err": request.query_params.get("line_err"),
        "sign_err": request.query_params.get("sign_err"), "line_choices": line_choices(),
        "depth": safeguards.depth(res.borrower_type or loan.borrower_type.value, loan.answers), "doc_key": doc_key,
        "sup": suppliers.filled(loan.answers, res.activity_id)[0], "sup_docs": loan_report.supplier_doc_keys(loan, res),
        "outstanding": es.outstanding(loan, res, st, db.uploads_for(loan_id)), "undeclared": es.undeclared(act, loan.answers),
    }, lock=meta.get("bank"))


@app.post("/loan/{loan_id}/safeguards")
async def loan_safeguards(request: Request, loan_id: int):
    """Officer ticks the safeguards documents held. A record for the file; the result itself still
    comes from the safeguards question."""
    if not db.get(loan_id):
        raise HTTPException(404)
    meta = db.get_meta(loan_id)
    sb = staff_bank(request, meta.get("bank"))
    user = staff_user(request, sb)
    if not can(user, "work_ticket"):
        return _deny(request, "Only loan officers and admins can verify documents.")
    form = await request.form()
    held = sorted({k[4:] for k in form if k.startswith("mss_")})
    db.update_meta(loan_id, mss_held=held)
    ws.log(sb["slug"], loan_id, user["name"], user["role"], "Safeguards documents recorded", f"{len(held)} held")
    return RedirectResponse(f"/loan/{loan_id}#safeguards", status_code=303)


@app.get("/loan/{loan_id}/memo", response_class=HTMLResponse)
def loan_memo(request: Request, loan_id: int):
    """One-page screening memo for the credit file: result, every criterion with its JNGT citation, evidence."""
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    loan, res = got
    meta = db.get_meta(loan_id)
    st = _state(loan_id, res, meta)
    return _staff(request, "memo.html", {
        "loan": loan, "res": res, "act": activity_of(res), "meta": meta,
        "state": st, "impact": impact(loan), "grid_ef": GRID_EF, "ticket": ticket_of(meta),
        "home_bank": BANKS.get(meta.get("bank", "")), "log": ws.audit(loan_id=loan_id, limit=30),
        "today": date.today().isoformat(), "share": eligible_share(loan, res),
        "dups": [] if features.MVP else duplicates.find(loan, meta, db.all_files()),
        "parts": parts(loan, res), "green_jod": aligned_amount(loan, res),
    })


def _report_page(request: Request, loan, res, meta, back: str, staff: bool):
    """The report for one loan: green result, DNSH with the tool lookups, minimum safeguards."""
    act = activity_of(res)
    ctx = {"loan": loan, "res": res, "act": act, "meta": meta, "state": _state(loan.id, res, meta),
           "today": date.today().isoformat(), "back": back, "bank": BANKS.get(meta.get("bank") or "demo-bank")}
    ctx["impact"] = impact(loan)
    ctx["no_impact"] = NO_IMPACT.get(res.activity_id) if not ctx["impact"] else None
    ctx["rep"] = loan_report.build(loan, res, act, ctx["state"], aligned_amount(loan, res), meta.get("mss_held", []), db.uploads_for(loan.id), meta)
    return _staff(request, "loan_report.html", ctx, lock=meta.get("bank")) if staff \
        else templates.TemplateResponse(request, "loan_report.html", ctx)


@app.get("/loan/{loan_id}/report", response_class=HTMLResponse)
def loan_report_page(request: Request, loan_id: int):
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    return _report_page(request, got[0], got[1], db.get_meta(loan_id), f"/loan/{loan_id}", True)


@app.get("/my/{aid}/report", response_class=HTMLResponse)
def my_report(request: Request, aid: int):
    rows = _my(request, aid)
    if rows is None:
        return RedirectResponse("/track", status_code=303)
    loan, res, meta = rows[0]
    return _report_page(request, loan, res, meta, f"/my/{aid}", False)


@app.post("/loan/{loan_id}/checks")
async def loan_checks(request: Request, loan_id: int):
    """Officer ticks each document as checked (grade C/D -> A/B)."""
    if not db.get(loan_id):
        raise HTTPException(404)
    meta = db.get_meta(loan_id)
    sb = staff_bank(request, meta.get("bank"))
    user = staff_user(request, sb)
    if not can(user, "work_ticket"):
        return _deny(request, "Only loan officers and admins can verify documents.")
    form = await request.form()
    checked = {k[4:]: True for k in form if k.startswith("doc_")}
    # A question the borrower left open is settled by what the checked document shows: the
    # officer records the answer next to the document, under their own name.
    loan, res = db.get(loan_id)
    act = activity_of(res)
    settled = {}
    for dkey, qs in doc_questions(act, res, _state(loan_id, res, meta)).items():
        for f in qs:
            v = form.get("q_" + f.key)
            if f.type == "boolean":
                v = {"yes": True, "no": False}.get(v)
            if v not in ("", None) and dkey in checked:
                settled[f.key] = (v, dkey)
    if settled:
        loan.answers = {**loan.answers, **{k: v for k, (v, _) in settled.items()}}
        db.update_loan(loan_id, loan, screen(loan))
        by = {k: {"by": user["name"], "at": date.today().isoformat(), "doc": d} for k, (_, d) in settled.items()}
        meta = db.update_meta(loan_id, settled={**meta.get("settled", {}), **by})
        labels = {f.key: f.label for f in act.inputs}
        ws.log(sb["slug"], loan_id, user["name"], user["role"], "Answer recorded from a document",
               "; ".join(f"{labels.get(k, k)}: {'Yes' if v is True else 'No' if v is False else v}"
                         for k, (v, _) in settled.items())[:250])
    before = {k for k, v in meta.get("checked", {}).items() if v}
    changes = {"checked": checked}
    if set(checked) != before:
        changes["verified_by"] = user["name"]      # the second sign-off must come from someone else
    if form.get("action") == "to_credit":
        changes["to_credit_at"] = date.today().isoformat()
    db.update_meta(loan_id, **changes)
    added, removed = set(checked) - before, before - set(checked)
    if added or removed:
        ws.log(sb["slug"], loan_id, user["name"], user["role"], "Documents verified",
               f"+{len(added)} / -{len(removed)}: " + ", ".join(sorted(added | removed))[:250])
    if form.get("action") == "to_credit":
        ws.log(sb["slug"], loan_id, user["name"], user["role"], "Sent to credit")
    return RedirectResponse(f"/loan/{loan_id}#docs", status_code=303)


@app.post("/loan/{loan_id}/asset")
async def loan_asset(request: Request, loan_id: int):
    """Record what identifies the financed asset, so the same asset is not counted twice."""
    loan, meta, sb, user = _line_gate(request, loan_id)
    if not can(user, "work_ticket"):
        return _deny(request, "Only loan officers and admins can change the asset identifier.")
    form = await request.form()
    new = (form.get("asset_id") or "").strip()[:60] or None
    if new != loan.asset_id:
        loan.asset_id = new
        db.update_loan(loan_id, loan, db.get(loan_id)[1])
        ws.log(sb["slug"], loan_id, user["name"], user["role"], "Asset identifier set", new or "removed")
    return RedirectResponse(f"/loan/{loan_id}#asset", status_code=303)


@app.post("/loan/{loan_id}/signoff")
async def loan_signoff(request: Request, loan_id: int):
    """Second key. Credit risk (or the admin) signs off the green result the officer verified,
    or returns it. The person who verified the documents cannot sign off their own work.
    The sign-off covers the file exactly as it stands: any later change to answers, lines or
    document ticks removes it (evidence.digest)."""
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    loan, res = got
    meta = db.get_meta(loan_id)
    sb = staff_bank(request, meta.get("bank"))
    user = staff_user(request, sb)
    if not can(user, "signoff"):
        return _deny(request, "Only credit risk and admins can sign off a green result.")
    form = await request.form()
    note = (form.get("note") or "").strip()[:200]
    st = _state(loan_id, res, meta)
    if st.status != "verified":
        return RedirectResponse(f"/loan/{loan_id}#signoff", status_code=303)
    if form.get("action") == "return":
        db.update_meta(loan_id, signoff_returned={"by": user["name"], "at": date.today().isoformat(), "note": note},
                       ticket="in_review" if ticket_of(meta) == "new" else ticket_of(meta))
        ws.log(sb["slug"], loan_id, user["name"], user["role"], "Returned to the loan officer", note)
        return RedirectResponse(f"/loan/{loan_id}#signoff", status_code=303)
    if meta.get("verified_by") == user["name"]:
        return RedirectResponse(f"/loan/{loan_id}?sign_err=same#signoff", status_code=303)
    if duplicates.blocking(duplicates.find(loan, meta, db.all_files())):
        return RedirectResponse(f"/loan/{loan_id}?sign_err=dup#signoff", status_code=303)
    from datetime import UTC, datetime
    db.update_meta(loan_id, signoff_returned=None,
                   signoff=signoff_record(res, meta.get("checked", {}), user["name"], user["role"],
                                          datetime.now(UTC).isoformat(timespec="seconds")))
    ws.log(sb["slug"], loan_id, user["name"], user["role"], "Green result signed off", note)
    return RedirectResponse(f"/loan/{loan_id}#signoff", status_code=303)


def line_choices() -> list[tuple[str, list]]:
    """What a further line can finance: the guided activities, then the catalogue by sector."""
    guided, catalogue = visible_activities()
    return [("Most common", guided)] + list(catalogue.items())


def _line_gate(request: Request, loan_id: int):
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    meta = db.get_meta(loan_id)
    sb = staff_bank(request, meta.get("bank"))
    user = staff_user(request, sb)
    return got[0], meta, sb, user


def _line_input(loan: LoanRequest, label, amount) -> tuple[str, float] | None:
    """A line needs a name and an amount that leaves something on the first line."""
    label = (label or "").strip()[:80]
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return None
    left = loan.amount_jod - sum(l.amount_jod for l in loan.lines)
    if loan.eligible_amount_jod is not None and not loan.lines:
        left = loan.amount_jod          # an older single eligible amount is replaced by the lines
    if not label or amount <= 0 or amount >= left:
        return None
    return label, amount


def _save_lines(loan: LoanRequest, meta: dict, sb: dict, user: dict, action: str, detail: str) -> None:
    loan.eligible_amount_jod = None
    db.update_loan(loan.id, loan, screen(loan))
    ws.log(sb["slug"], loan.id, user["name"], user["role"], action, detail)


@app.post("/loan/{loan_id}/lines")
async def loan_line_add(request: Request, loan_id: int):
    """Split the facility: add a line with its own purpose and amount. A line that finances a
    taxonomy activity goes on to that activity's questions; a general-purpose line is Out of scope."""
    loan, meta, sb, user = _line_gate(request, loan_id)
    if not can(user, "work_ticket"):
        return _deny(request, "Only loan officers and admins can split a loan into lines.")
    form = await request.form()
    ok = _line_input(loan, form.get("label"), form.get("amount_jod"))
    kind = form.get("finances") or "general"
    if not ok or (kind != "general" and kind not in load_activities()):
        return RedirectResponse(f"/loan/{loan_id}?line_err=1#lines", status_code=303)
    label, amount = ok
    if kind == "general":
        loan.lines.append(LoanLine(label=label, amount_jod=amount, purpose_type="general"))
        _save_lines(loan, meta, sb, user, "Added a loan line", f"{label}: {amount:,.0f} JD, no taxonomy activity")
        return RedirectResponse(f"/loan/{loan_id}#lines", status_code=303)
    return RedirectResponse(f"/loan/{loan_id}/lines/new?activity={quote(kind)}&label={quote(label)}&amount={amount}",
                            status_code=303)


@app.get("/loan/{loan_id}/lines/new", response_class=HTMLResponse)
def loan_line_form(request: Request, loan_id: int, activity: str, label: str, amount: float):
    loan, meta, sb, user = _line_gate(request, loan_id)
    act = scoped(activity, loan.borrower_type.value)
    if not act or not _line_input(loan, label, amount):
        return RedirectResponse(f"/loan/{loan_id}?line_err=1#lines", status_code=303)
    return _staff(request, "line.html", {"loan": loan, "act": act, "label": label, "amount": amount},
                  lock=meta.get("bank"))


@app.post("/loan/{loan_id}/lines/new")
async def loan_line_save(request: Request, loan_id: int):
    loan, meta, sb, user = _line_gate(request, loan_id)
    if not can(user, "work_ticket"):
        return _deny(request, "Only loan officers and admins can split a loan into lines.")
    form = await request.form()
    act = scoped(form.get("activity") or "", loan.borrower_type.value)
    ok = _line_input(loan, form.get("label"), form.get("amount_jod"))
    if not act or not ok:
        return RedirectResponse(f"/loan/{loan_id}?line_err=1#lines", status_code=303)
    answers = {}
    for f in act.inputs:
        v = form.get("a_" + f.key)
        if f.type == "boolean":
            v = {"yes": True, "no": False}.get(v)
        answers[f.key] = v if v not in ("", None) else None
    label, amount = ok
    loan.lines.append(LoanLine(label=label, amount_jod=amount, activity_id=act.id, answers=answers))
    _save_lines(loan, meta, sb, user, "Added a loan line", f"{label}: {amount:,.0f} JD, {act.name}"[:250])
    return RedirectResponse(f"/loan/{loan_id}#lines", status_code=303)


@app.post("/loan/{loan_id}/lines/{n}/delete")
async def loan_line_delete(request: Request, loan_id: int, n: int):
    loan, meta, sb, user = _line_gate(request, loan_id)
    if not can(user, "work_ticket"):
        return _deny(request, "Only loan officers and admins can split a loan into lines.")
    if 0 <= n < len(loan.lines):
        gone = loan.lines.pop(n)
        _save_lines(loan, meta, sb, user, "Removed a loan line", f"{gone.label}: {gone.amount_jod:,.0f} JD")
    return RedirectResponse(f"/loan/{loan_id}#lines", status_code=303)




@app.get("/b/{slug}/loan/{loan_id}/docs", response_class=HTMLResponse)
def bank_docs(request: Request, slug: str, loan_id: int, err: str | None = None):
    """Borrower uploads a photo or PDF for each document still needed."""
    bank = _bank(slug)
    got = db.get(loan_id)
    meta = db.get_meta(loan_id)
    if not got or meta.get("bank") != slug:
        raise HTTPException(404)
    if not sme_ok(request, loan_id, meta):
        return RedirectResponse("/track", status_code=303)
    if meta.get("app"):
        return RedirectResponse(f"/my/{meta['app']}#docs", status_code=303)
    loan, res = got
    return templates.TemplateResponse(request, "bank_docs.html", {
        "bank": bank, "loan": loan, "state": _state(loan_id, res, meta), "uploads": db.uploads_for(loan_id),
        "err": err,
    })


@app.post("/b/{slug}/loan/{loan_id}/docs")
async def bank_docs_upload(request: Request, slug: str, loan_id: int):
    _bank(slug)
    meta = db.get_meta(loan_id)
    if meta.get("bank") != slug or not sme_ok(request, loan_id, meta):
        raise HTTPException(404)
    form = await request.form()
    f = form.get("file")
    key = form.get("doc_key") or ""
    if not f or not getattr(f, "filename", ""):
        return RedirectResponse(f"/b/{slug}/loan/{loan_id}/docs?err=nofile", status_code=303)
    data = await f.read()
    ctype = (f.content_type or "").lower()
    if ctype not in ALLOWED_UPLOADS or len(data) > MAX_UPLOAD:
        return RedirectResponse(f"/b/{slug}/loan/{loan_id}/docs?err=type", status_code=303)
    db.add_upload(loan_id, key[:60], Path(f.filename).name[:120], ctype, data)
    ws.log(slug, loan_id, "SME (no account)", "borrower", "Uploaded document", Path(f.filename).name[:80])
    return RedirectResponse(f"/b/{slug}/loan/{loan_id}/docs#{key}", status_code=303)


@app.get("/upload/{upload_id}")
def get_upload(request: Request, upload_id: int):
    row = db.get_upload(upload_id)
    if not row:
        raise HTTPException(404)
    loan_id, name, ctype, data = row
    # the SME who applied, or a bank user (demo: anyone who picked a bank user; production: bank SSO)
    if not (sme_ok(request, loan_id, db.get_meta(loan_id)) or ws.get_user(request.cookies.get("staff_user"))):
        raise HTTPException(404)
    disp = "inline" if ctype.startswith("image/") or ctype == "application/pdf" else "attachment"
    return Response(data, media_type=ctype, headers={
        "Content-Disposition": f'{disp}; filename="{name.replace(chr(34), "")}"',
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"})


def lifecycle(loan, res, meta, st) -> list[dict]:
    """Steps of one loan file, design doc 'Workflow' and 'How missing items are handled'."""
    docs_ok = sum(1 for d in st.docs if d.ok)
    return [
        {"name": "Screened", "done": True, "when": loan.created_at.date().isoformat(),
         "note": f"{res.activity_name}"},
        {"name": "Sent to the bank", "done": bool(meta.get("sent_at") or meta.get("channel") == "officer"),
         "when": (meta.get("sent_at") or "")[:10],
         "note": "From the bank's own link" if meta.get("channel") == "borrower_link" else "Entered by the officer"},
        {"name": "Documents verified", "done": bool(st.docs) and docs_ok == len(st.docs),
         "when": "", "note": f"{docs_ok} of {len(st.docs)} at grade A or B"},
        {"name": "Approved by credit", "done": bool(meta.get("approved_at")), "when": meta.get("approved_at", ""),
         "note": ("Subject to: " + "; ".join(st.conditions)) if meta.get("approved_at") and st.conditions else ""},
        {"name": "Disbursed against proof", "done": bool(meta.get("disbursed_at")), "when": meta.get("disbursed_at", ""),
         "note": f"Missing proof due by {meta['proof_deadline']}" if meta.get("proof_deadline") and st.missing else ""},
        {"name": "6-month reading", "done": meta.get("reading_6m") is not None, "when": "", "note": ""},
        {"name": "12-month reading", "done": meta.get("reading_12m") is not None, "when": "", "note": ""},
    ]


@app.get("/loan/{loan_id}/track", response_class=HTMLResponse)
def loan_track(request: Request, loan_id: int):
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    loan, res = got
    meta = db.get_meta(loan_id)
    st = _state(loan_id, res, meta)
    imp = impact(loan)
    readings = []
    for k, months in (("reading_6m", 6), ("reading_12m", 12)):
        if meta.get(k) is not None and imp.get("kwh"):
            est = imp["kwh"] * months / 12
            readings.append({"months": months, "actual": meta[k], "estimate": round(est),
                             "pct": round(100 * float(meta[k]) / est)})
    return templates.TemplateResponse(request, "track.html", {
        "loan": loan, "res": res, "meta": meta, "state": st, "steps": lifecycle(loan, res, meta, st),
        "impact": imp, "readings": readings,
    })


@app.post("/loan/{loan_id}/track")
async def loan_track_update(request: Request, loan_id: int):
    """Officer steps: approve, disburse (starts the proof deadline), record meter readings."""
    from datetime import timedelta
    from .evidence import PROOF_DAYS_DEFAULT
    if not db.get(loan_id):
        raise HTTPException(404)
    form = await request.form()
    a = form.get("action")
    today = date.today()
    if a == "approve":
        db.update_meta(loan_id, approved_at=today.isoformat())
    elif a == "disburse":
        db.update_meta(loan_id, disbursed_at=today.isoformat(),
                       proof_deadline=(today + timedelta(days=PROOF_DAYS_DEFAULT)).isoformat())
    elif a == "reading":
        ch = {}
        for k in ("reading_6m", "reading_12m"):
            v = form.get(k)
            if v not in (None, ""):
                ch[k] = float(v)
        db.update_meta(loan_id, **ch)
    return RedirectResponse(f"/loan/{loan_id}/track", status_code=303)


@app.get("/portfolio", response_class=HTMLResponse)
def portfolio(request: Request):
    """Book view: every screened loan by status, sector and impact."""
    acts = load_activities()
    rows, by_status, by_sector = [], {}, {}
    kwh = tco2 = 0.0
    for loan, res, meta in db.all_files():
        st = _state(loan.id, res, meta)
        key = st.headline if st.status in ("confirmed", "verified", "provisional", "lapsed") else VERDICT_LABEL[res.verdict.value].split(" (")[0]
        if st.status == "lapsed":
            cls = "lapsed"
        elif st.status in ("confirmed", "verified", "provisional"):
            cls = st.potential
        else:
            cls = res.verdict.value
        b = by_status.setdefault(key, {"n": 0, "jod": 0.0, "cls": cls})
        b["n"] += 1
        b["jod"] += loan.amount_jod
        act = acts.get(res.activity_id or "")
        sec = act.sector if act else "No JNGT activity"
        s2 = by_sector.setdefault(sec, {"n": 0, "jod": 0.0, "green": 0.0})
        s2["n"] += 1
        s2["jod"] += loan.amount_jod
        s2["green"] += aligned_amount(loan, res)
        if st.status == "confirmed":
            imp = impact(loan)
            kwh += imp.get("kwh", 0)
            tco2 += imp.get("tco2e", 0)
        rows.append({"loan": loan, "res": res, "state": st, "sector": sec})
    order = ["Confirmed Green", "Green awaiting sign-off", "Provisional Green", "Confirmed Amber",
             "Amber awaiting sign-off", "Provisional Amber", "Lapsed", "Red",
             "Out of scope", "Requiring further evidence"]
    statuses = sorted(by_status.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99)
    return templates.TemplateResponse(request, "portfolio.html", {
        "rows": rows, "statuses": statuses, "sectors": sorted(by_sector.items(), key=lambda kv: -kv[1]["jod"]),
        "total": sum(r["loan"].amount_jod for r in rows), "kwh": kwh, "tco2": round(tco2, 1),
    })


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    """Bank dashboard: tickets, green loans, energy and CO2 monitoring, Template 3 at a glance."""
    sb = staff_bank(request)
    rows, files = [], []
    for loan, res, meta in db.all_files():
        if meta.get("bank") != sb["slug"] or (meta.get("channel") == "borrower_link" and not meta.get("sent_at")):
            continue
        files.append((loan, res, meta))
        st = _state(loan.id, res, meta)
        imp = impact(loan) if (st.potential or res.verdict.value) in ("green", "amber") else {}
        mon = None
        for k, months in (("reading_12m", 12), ("reading_6m", 6)):
            if meta.get(k) is not None and imp.get("kwh"):
                mon = {"months": months, "pct": round(100 * float(meta[k]) / (imp["kwh"] * months / 12))}
                break
        rows.append({"loan": loan, "res": res, "state": st, "ticket": ticket_of(meta), "imp": imp, "mon": mon,
                     "meta": meta, "sent": (meta.get("sent_at") or loan.created_at.isoformat())[:10]})
    counts = {k: sum(1 for r in rows if r["ticket"] == k) for k in ws.TICKET}
    approved_green = [r for r in rows if r["ticket"] == "approved"
                      or (r["meta"].get("channel") == "api" and r["state"].status == "confirmed")]
    stage = {"verify": sum(1 for r in rows if r["state"].status in ("provisional", "unknown")),
             "signoff": sum(1 for r in rows if r["state"].status == "verified"),
             "confirmed": sum(1 for r in rows if r["state"].status == "confirmed"),
             "not_green": sum(1 for r in rows if r["state"].status in ("final", "lapsed"))}
    f = compute([(l, r) for l, r, _ in files], date.today(), None, confirmed_ids(files))
    live = [r for r in rows if r["ticket"] == "approved" and r["imp"]]
    kpi = {
        "open": counts["new"] + counts["in_review"] + counts["docs_missing"],
        "green_jod": sum(aligned_amount(r["loan"], r["res"]) for r in approved_green),
        "tco2": round(sum(r["imp"].get("tco2e", 0) for r in live), 1),
        "mwh": round(sum(r["imp"].get("kwh", 0) for r in live) / 1000),
        "t3": f.stock_kjod,
    }
    rows.sort(key=lambda r: ({"new": 0, "docs_missing": 1, "in_review": 2, "approved": 3, "rejected": 4}[r["ticket"]],
                             -(r["loan"].id or 0)))
    kpi["closed"] = counts["approved"] + counts["rejected"]
    # confirmed lending granted per month, last 12 months (Green and Amber kept apart)
    today = date.today()
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        months.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    months.reverse()
    by_month = {k: {"green": 0.0, "amber": 0.0} for k in months}
    conf = confirmed_ids(files)
    for loan, res, meta in files:
        k = (loan.granted_on.year, loan.granted_on.month)
        if loan.id in conf and k in by_month and meta.get("disbursed_at"):
            for v_ in ("green", "amber"):
                by_month[k][v_] += aligned_amount(loan, res, v_)
    top = max([v["green"] + v["amber"] for v in by_month.values()] + [1])
    step = next(s_ for s_ in (10000, 20000, 25000, 50000, 100000, 200000, 250000, 500000, 1000000) if s_ * 4 >= top)
    series = {"max": step * 4, "ticks": [step * i for i in range(5)],
              "bars": [{"label": f"{date(y_, m_, 1):%b}", "year": y_, "month": f"{date(y_, m_, 1):%B %Y}",
                        "green": v["green"], "amber": v["amber"]} for (y_, m_), v in by_month.items()]}
    mons = [r["mon"]["pct"] for r in rows if r["mon"]]
    kpi["mon_avg"] = round(sum(mons) / len(mons)) if mons else None
    kpi["mon_n"] = len(mons)
    kpi["confirmed_n"] = len(conf)
    kpi["wait_docs"] = counts["docs_missing"]
    kpi["wait_signoff"] = sum(1 for r in rows if r["state"].status == "verified")
    bd = breakdown.compute(files, lambda l, r, m: _state(l.id, r, m), date.today())
    return _staff(request, "dashboard.html", {"rows": rows, "counts": counts, "kpi": kpi, "f": f, "bd": bd, "series": series, "stage": stage,
                                              "recent": ([r for r in rows if r["state"].status in ("provisional", "unknown", "verified")]
                                                         if view_mode(sb) == "api" else
                                                         [r for r in rows if r["ticket"] not in ("approved", "rejected")])[:8]})


@app.get("/officer", response_class=HTMLResponse)
def officer(request: Request):
    """Officer queue: files sent from the bank's link first, then every screening."""
    sb = staff_bank(request)
    rows = []
    for loan, res, meta in db.all_files():
        if meta.get("bank") != sb["slug"]:
            continue          # each bank sees only the files sent to it
        st = _state(loan.id, res, meta)
        if meta.get("channel") == "borrower_link" and not meta.get("sent_at"):
            continue          # SME has not pressed Send: the bank does not see it
        rows.append({"loan": loan, "res": res, "meta": meta, "state": st, "ticket": ticket_of(meta),
                     "sent": (meta.get("sent_at") or loan.created_at.isoformat())[:10]})
    tab = request.query_params.get("status") or ("verify" if view_mode(sb) == "api" else "open")
    counts = {k: sum(1 for r in rows if r["ticket"] == k) for k in ws.TICKET}
    if tab == "open":
        shown = [r for r in rows if r["ticket"] in ("new", "in_review", "docs_missing")]
    elif tab == "closed":
        shown = [r for r in rows if r["ticket"] in ("approved", "rejected")]
    elif tab == "signoff":
        shown = [r for r in rows if r["state"].status == "verified"]
    elif tab == "verify":
        shown = [r for r in rows if r["state"].status in ("provisional", "unknown")]
    elif tab == "confirmed":
        shown = [r for r in rows if r["state"].status == "confirmed"]
    elif tab in ws.TICKET:
        shown = [r for r in rows if r["ticket"] == tab]
    else:
        shown = rows
    order = {"new": 0, "docs_missing": 1, "in_review": 2, "approved": 3, "rejected": 4}
    shown.sort(key=lambda r: (order[r["ticket"]], -(r["loan"].id or 0)))
    return _staff(request, "officer.html", {"rows": shown, "counts": counts, "tab": tab, "total": len(rows),
                                            "n_verify": sum(1 for r in rows if r["state"].status in ("provisional", "unknown")),
                                            "n_confirmed": sum(1 for r in rows if r["state"].status == "confirmed"),
                                            "n_signoff": sum(1 for r in rows if r["state"].status == "verified")})


def ticket_of(meta: dict) -> str:
    t = meta.get("ticket")
    if t in ws.TICKET:
        return t
    return "new" if meta.get("channel") in ("borrower_link", "api") else "in_review"


@app.post("/loan/{loan_id}/ticket")
async def loan_ticket(request: Request, loan_id: int):
    """Officer moves the ticket: in review, docs missing, approved, rejected. Logged with the user."""
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    meta = db.get_meta(loan_id)
    sb = staff_bank(request, meta.get("bank"))
    user = staff_user(request, sb)
    if not can(user, "work_ticket"):
        return _deny(request, "Only loan officers and admins can change a ticket.")
    form = await request.form()
    new = form.get("status")
    if new not in ws.TICKET:
        raise HTTPException(400)
    note = (form.get("note") or "").strip()[:200]
    db.update_meta(loan_id, ticket=new, **({"approved_at": date.today().isoformat()} if new == "approved" else {}))
    ws.log(sb["slug"], loan_id, user["name"], user["role"], f"Ticket → {ws.TICKET[new][0]}", note)
    return RedirectResponse(f"/loan/{loan_id}", status_code=303)


@app.get("/b/{slug}", response_class=HTMLResponse)
def bank_home(request: Request, slug: str):
    bank = _bank(slug)
    link = str(request.url_for("bank_start", slug=slug))
    if request.headers.get("x-forwarded-proto") == "https":
        link = link.replace("http://", "https://", 1)
    return templates.TemplateResponse(request, "bank_home.html", {"bank": bank, "link": link})


@app.get("/b/{slug}/qr.svg")
def bank_qr(request: Request, slug: str):
    import io

    import qrcode
    import qrcode.image.svg
    _bank(slug)
    link = str(request.url_for("bank_start", slug=slug))
    if request.headers.get("x-forwarded-proto") == "https":
        link = link.replace("http://", "https://", 1)
    buf = io.BytesIO()
    qrcode.make(link, image_factory=qrcode.image.svg.SvgPathImage, border=2).save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


@app.get("/b/{slug}/loan/{loan_id}", response_class=HTMLResponse)
def bank_result(request: Request, slug: str, loan_id: int):
    bank = _bank(slug)
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    loan, res = got
    meta = db.get_meta(loan_id)
    if meta.get("bank") != slug:
        raise HTTPException(404)
    if not sme_ok(request, loan_id, meta):
        return RedirectResponse("/track", status_code=303)
    if meta.get("app"):
        return RedirectResponse(f"/my/{meta['app']}", status_code=303)
    act = activity_of(res)
    return templates.TemplateResponse(request, "bank_result.html", {
        "bank": bank, "loan": loan, "res": res, "act": act, "meta": meta,
        "state": _state(loan_id, res, meta), "offer": offer_for(bank, res.activity_id),
        "tips": suggestions(loan, res), "impact": impact(loan), "uploads": db.uploads_for(loan_id),
        "ticket": ticket_of(meta), "sme_status": ws.SME_STATUS[ticket_of(meta)],
        "card": sme_card(act, res, _state(loan_id, res, meta)),
    })


@app.post("/b/{slug}/loan/{loan_id}/send")
async def bank_send(request: Request, slug: str, loan_id: int):
    """SME presses Send: ticket 'new' in that bank's queue; a one-time code goes to their phone or email."""
    _bank(slug)
    meta = db.get_meta(loan_id)
    if meta.get("bank") != slug or not sme_ok(request, loan_id, meta):
        raise HTTPException(404)
    form = await request.form()
    contact = (form.get("contact") or "").strip()[:80]
    if not contact:
        return RedirectResponse(f"/b/{slug}/loan/{loan_id}?need=contact#send", status_code=303)
    from datetime import datetime, UTC
    db.update_meta(loan_id, sent_at=datetime.now(UTC).isoformat(timespec="seconds"), ticket="new",
                   sme_contact=contact, sme_code=ws.new_code())
    ws.log(slug, loan_id, "SME (no account)", "borrower", "Sent to bank", "one-time code issued (mock)")
    return RedirectResponse(f"/b/{slug}/loan/{loan_id}", status_code=303)


@app.get("/result/{loan_id}")
def market_result(request: Request, loan_id: int):
    """Old result link: the SME dashboard replaced it."""
    if not db.get(loan_id):
        raise HTTPException(404)
    return RedirectResponse(f"/my/{apps.app_id(loan_id, db.get_meta(loan_id))}", status_code=303)


def _phone(v: str) -> str:
    """Last nine digits of a mobile number, so 079..., +96279... and 0096279... all match. '' when it is not a number."""
    digits = "".join(ch for ch in v if ch.isdigit())
    return digits[-9:] if len(digits) >= 9 else ""


def track_find(who: str):
    """The sent application a borrower means: by reference, or by the mobile number or email given when sending.
    Several under one contact: the most recent. -> (loan, meta) or None."""
    who = who.strip()
    if not who:
        return None
    ref, phone, hit = who.upper(), _phone(who), None
    for loan, _, meta in db.all_files():
        if not meta.get("sme_code"):
            continue
        contact = meta.get("sme_contact") or ""
        if loan.bank_ref.upper() == ref:
            return loan, meta
        if (phone and _phone(contact) == phone) or ("@" in who and contact.lower() == who.lower()):
            if hit is None or loan.id > hit[0].id:
                hit = (loan, meta)
    return hit


@app.get("/track", response_class=HTMLResponse)
def track_form(request: Request, err: str | None = None):
    return templates.TemplateResponse(request, "track_login.html", {"err": err, "who": "", "step": 1})


@app.post("/track")
async def track_login(request: Request):
    """Step 1: mobile number or reference. Step 2: the one-time code (sent by SMS/email in production; shown on
    screen in the demo). Either way in, the code is required."""
    form = await request.form()
    who = (form.get("who") or form.get("ref") or "").strip()[:80]
    code = (form.get("code") or "").strip()
    found = track_find(who)
    if not code:
        if not found:
            return templates.TemplateResponse(request, "track_login.html", {"err": "who", "who": who, "step": 1})
        return templates.TemplateResponse(request, "track_login.html", {
            "err": None, "who": who, "step": 2, "demo_code": found[1]["sme_code"]})
    if found and found[1]["sme_code"] == code:
        loan, meta = found
        aid = meta.get("app")
        r = RedirectResponse(f"/my/{aid}" if aid else f"/b/{meta['bank']}/loan/{loan.id}", status_code=303)
        r.set_cookie(f"sme_{aid or loan.id}", meta["sme_token"], max_age=3600 * 24 * 90, httponly=True,
                     samesite="lax")
        if meta.get("bank"):
            ws.log(meta["bank"], loan.id, "SME (no account)", "borrower", "Opened status with one-time code")
        return r
    if form.get("who") and found:
        return templates.TemplateResponse(request, "track_login.html", {
            "err": "code", "who": who, "step": 2, "demo_code": found[1]["sme_code"]})
    return RedirectResponse("/track?err=1", status_code=303)


def demo_api_loan(n: int) -> LoanRequest:
    """Example loans as a bank's loan system would send them (fictional borrowers)."""
    from .demo import EE_OK, EV_OK, SOLAR_OK
    cases = [("Northern Cold Stores", "sme", "energy.solar_pv", 64000, {**SOLAR_OK, "grid_permit": None, "mss_ok": None}),
             ("Jabal Logistics (electric vans)", "corporate", "transport.passenger_vehicles", 90000,
              {**EV_OK, "vehicle_category": "N1 light commercial vehicle", "mss_ok": None}),
             ("Aqaba Guest House", "sme", "construction.ee_equipment", 18000, {**EE_OK, "mss_ok": None}),
             ("Family car, hybrid", "individual", "transport.passenger_vehicles", 21000, {**EV_OK, "powertrain": "Hybrid (HEV)"})]
    name, btype, act, amt, answers = cases[n % len(cases)]
    return LoanRequest(bank_ref=f"LOS-{100200 + n}", borrower_name=name, borrower_type=btype, activity_id=act,
                       amount_jod=amt, answers=answers)


@app.get("/admin", response_class=HTMLResponse)
def admin(request: Request):
    sb = staff_bank(request)
    if not can(staff_user(request, sb), "admin"):
        return _deny(request, "Only the bank's admin can manage offers, branding and users.")
    return _staff(request, "admin.html", {"log": ws.audit(bank=sb["slug"], limit=60), "ROLES": ws.ROLES,
                                          "SME_STATUS": ws.SME_STATUS, "INTEGRATION": INTEGRATION,
                                          "LOAN_SYSTEMS": LOAN_SYSTEMS, "api_url": str(request.base_url) + "api/screen"})


@app.post("/admin")
async def admin_save(request: Request):
    sb = staff_bank(request)
    user = staff_user(request, sb)
    if not can(user, "admin"):
        return _deny(request, "Only the bank's admin can manage offers, branding and users.")
    form = await request.form()
    what = form.get("what")
    if what == "user":
        ws.add_user(sb["slug"], form.get("name") or "", form.get("role") or "")
        ws.log(sb["slug"], None, user["name"], user["role"], "Added user", f"{form.get('name')} ({form.get('role')})")
    elif what == "integration":
        ov = ws.bank_overrides(sb["slug"])
        mode, system = form.get("integration"), form.get("loan_system")
        if mode in INTEGRATION:
            ov["integration"] = mode
        if system in LOAN_SYSTEMS:
            ov["loan_system"] = system
        ws.save_bank_overrides(sb["slug"], ov)
        ws.log(sb["slug"], None, user["name"], user["role"], "Changed how the bank connects",
               f"{INTEGRATION.get(ov.get('integration', 'leads'))} · {ov.get('loan_system', LOAN_SYSTEMS[0])}")
    elif what == "api_example":
        n = sum(1 for l, _, m in db.all_files() if m.get("bank") == sb["slug"] and m.get("channel") == "api")
        api_file(sb["slug"], demo_api_loan(n))
        return RedirectResponse("/officer?status=all", status_code=303)
    elif what == "bank":
        import re
        ov = ws.bank_overrides(sb["slug"])
        tag = (form.get("tagline") or "").strip()[:80]
        if tag:
            ov["tagline"] = tag
        col = (form.get("colour") or "").strip()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", col):
            ov["colour"] = col
        products = [dict(p) for p in sb["products"]]
        for i, p in enumerate(products):
            for k in ("name", "finances", "rate"):
                v = (form.get(f"p{i}_{k}") or "").strip()[:100]
                if v:
                    p[k] = v
            t = form.get(f"p{i}_tenor")
            if t and t.isdigit() and 1 <= int(t) <= 360:
                p["max_tenor_months"] = int(t)
        ov["products"] = products
        ws.save_bank_overrides(sb["slug"], ov)
        ws.log(sb["slug"], None, user["name"], user["role"], "Updated offers and branding")
    return RedirectResponse("/admin", status_code=303)


EXCLUDE_REASON = {
    "amber": "Amber: transition, not fully green (JNGT FAQs Q2.5, p.5)",
    "red": "Red: not aligned",
    "out_of_scope": "No JNGT activity financed (JNGT Table 3-2, p.16)",
    "insufficient_information": "Requiring further evidence (JNGT FAQs Q3.8, p.9)",
}


INSTRUMENTS = ["Green bond", "Green sukuk", "Green shares", "Other green instrument"]


def other_green(slug: str, period_end: date, assets: float | None = None) -> tuple[OtherGreen | None, list[dict]]:
    """Section 2 entries for the half-year ending period_end. None when the bank has entered nothing:
    rows 11-12 then stay blank rather than repeat the lending figure as if it were complete."""
    end = half_year(period_end)[1].isoformat()
    items = [i for i in (ws.get_setting(f"other:{slug}") or []) if i.get("period_end") == end]
    if not items:
        return None, []
    return OtherGreen(sum(i["stock_jod"] for i in items), sum(i["flow_jod"] for i in items), assets, len(items)), items


def demo_bank_figures() -> None:
    """MVP demo only: what a bank's core banking export would bring, so the CBJ report opens filled.
    Loans granted before the current half-year get an example outstanding balance (90% of the amount),
    and each bank gets one example Section 2 holding. Fictional values, labelled as examples on the page."""
    if not features.MVP:
        return
    start_, end_ = half_year(date.today())
    for loan, _res, meta in db.all_files():
        if meta.get("bank") and loan.granted_on < start_ and loan.outstanding_jod is None:
            db.set_outstanding(loan.id, round(loan.amount_jod * 0.9, -2))
    for slug in BANKS:
        if ws.get_setting(f"other:{slug}") is None:
            ws.set_setting(f"other:{slug}", [{
                "id": "example1", "period_end": end_.isoformat(), "kind": "Green sukuk",
                "name": "Example green sukuk holding", "basis": "Example entry for the demo",
                "stock_jod": 500000.0, "flow_jod": 0.0, "by": "Example data", "at": date.today().isoformat()}])


def report_defaults(total: float | None, assets: float | None) -> tuple[float | None, float | None, bool]:
    """In the MVP demo the bank-wide totals arrive pre-filled with example values. -> (total, assets, is_example)"""
    if features.MVP and total is None and assets is None:
        return features.EXAMPLE_TOTALS["total"], features.EXAMPLE_TOTALS["assets"], True
    return total, assets, False


def _manual(other, assets, other_stock, other_flow):
    """MVP report: other green instruments typed in the form replace the stored Section 2 entries."""
    if other_stock is None and other_flow is None:
        return other
    if not (other_stock or other_flow):
        return None
    return OtherGreen(other_stock or 0.0, other_flow or 0.0, assets, 1)


def _num(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


PORTFOLIO_EXAMPLE = json.loads((BASE / "data" / "portfolio_example.json").read_text(encoding="utf-8"))


@app.get("/portfolio-screen", response_class=HTMLResponse)
def portfolio_screen(request: Request):
    """Bank side: a loan book pre-screened from its use-of-proceeds text into five groups. Upload is Coming soon;
    the page shows an illustrative example (data/portfolio_example.json), never a real institution's data."""
    return _staff(request, "portfolio_screen.html", {"ex": PORTFOLIO_EXAMPLE})


@app.get("/report", response_class=HTMLResponse)
def report(request: Request, period_end: str | None = None, total: float | None = None,
           bank_name: str | None = None, assets: float | None = None):
    pe = date.fromisoformat(period_end) if period_end else date.today()
    start_, end_ = half_year(pe)
    total, assets, example_totals = report_defaults(total, assets)
    prev_end = half_year(date.today())[0] - timedelta(days=1)
    periods = [half_year(date.today()), half_year(prev_end)]
    sb = staff_bank(request)
    bank = bank_name or sb["name"]
    files = [f for f in db.all_files() if f[2].get("bank") == sb["slug"]]
    pairs = [(l, r) for l, r, _ in files]
    conf = confirmed_ids(files)
    counted, excluded = [], []
    for loan, res, meta in files:
        st = _state(loan.id, res, meta)
        share = eligible_share(loan, res)
        out = loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod
        if loan.granted_on > end_:
            excluded.append((loan, "Granted after the period end"))
        elif st.status == "lapsed":
            excluded.append((loan, "Lapsed: proof not delivered by the deadline"))
        elif share and loan.id in conf:
            counted.append({"loan": loan, "share": share, "stock": share * out, "split": bool(res.lines),
                            "flow": share * loan.amount_jod if start_ <= loan.granted_on <= end_ else 0.0})
        elif share and st.status == "verified":
            excluded.append((loan, "Documents verified, awaiting the second sign-off"))
        elif share:
            excluded.append((loan, EXCLUDE_REASON["insufficient_information"]))
        else:
            excluded.append((loan, EXCLUDE_REASON.get(res.verdict.value, res.verdict.value)))
    other, items = other_green(sb["slug"], pe, assets)
    q = request.query_params
    other = _manual(other, assets, _num(q.get("other_stock")), _num(q.get("other_flow")))
    f = compute(pairs, pe, total, conf, other)
    if _num(q.get("b5")) is not None:       # typed by the bank: replaces the Ishara figure
        f.stock_jod = _num(q.get("b5"))
    if _num(q.get("b6")) is not None:
        f.flow_jod = _num(q.get("b6"))
    return _staff(request, "report.html", {
        "f": f, "pairs": pairs, "period_end": pe.isoformat(),
        "total": total, "assets": assets, "bank_name": bank, "counted": counted, "excluded": excluded,
        "export": ws.get_setting(f"export:{sb['slug']}"), "export_err": request.query_params.get("export_err"),
        "n_with_balance": sum(1 for c in counted if c["loan"].outstanding_jod is not None),
        "other": other, "items": items, "INSTRUMENTS": INSTRUMENTS, "other_err": request.query_params.get("other_err"),
        "example_totals": example_totals, "periods": periods, "period": (start_, end_),
    })


@app.post("/report/instruments")
async def report_instruments(request: Request):
    """Section 2 of Template 3: green bonds, sukuk and shares the bank holds, entered by hand.
    The tool does not screen them: the reporting user declares the amounts and the taxonomy basis,
    and the entry is logged with their name."""
    sb = staff_bank(request)
    user = staff_user(request, sb)
    if not can(user, "report"):
        return _deny(request, "Only reporting users and admins can enter other green instruments.")
    form = await request.form()
    pe = form.get("period_end") or date.today().isoformat()
    back = f"/report?period_end={quote(pe)}" + "".join(
        f"&{k}={quote(form.get(k))}" for k in ("total", "assets", "bank_name") if form.get(k))
    key = f"other:{sb['slug']}"
    items = ws.get_setting(key) or []
    if form.get("delete"):
        gone = [i for i in items if i["id"] == form.get("delete")]
        ws.set_setting(key, [i for i in items if i["id"] != form.get("delete")])
        for i in gone:
            ws.log(sb["slug"], None, user["name"], user["role"], "Removed a green instrument", i["name"])
        return RedirectResponse(back + "#section2", status_code=303)
    name, basis = (form.get("name") or "").strip()[:80], (form.get("basis") or "").strip()[:160]
    kind = form.get("kind") if form.get("kind") in INSTRUMENTS else INSTRUMENTS[-1]
    try:
        end = half_year(date.fromisoformat(pe))[1].isoformat()
        stock, flow = float(form.get("stock_jod") or 0), float(form.get("flow_jod") or 0)
    except ValueError:
        return RedirectResponse(back + "&other_err=1#section2", status_code=303)
    if not name or not basis or stock < 0 or (stock == 0 and flow == 0):
        return RedirectResponse(back + "&other_err=1#section2", status_code=303)
    items.append({"id": ws.new_token()[:8], "period_end": end, "kind": kind, "name": name, "basis": basis,
                  "stock_jod": stock, "flow_jod": flow, "by": user["name"], "at": date.today().isoformat()})
    ws.set_setting(key, items)
    ws.log(sb["slug"], None, user["name"], user["role"], "Entered a green instrument",
           f"{kind}: {name}, stock {stock:,.0f} JD, period end {end}")
    return RedirectResponse(back + "#section2", status_code=303)


@app.get("/report/loan-export-sample.csv")
def loan_export_sample(request: Request):
    """A CSV in the expected layout, pre-filled with this bank's loan references (demo balances = 90%)."""
    sb = staff_bank(request)
    lines = ["bank_ref,outstanding_jod"]
    for loan, _, meta in db.all_files():
        if meta.get("bank") == sb["slug"]:
            lines.append(f"{loan.bank_ref},{round(loan.amount_jod * 0.9)}")
    return Response("\n".join(lines) + "\n", media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="loan_export_sample.csv"'})


@app.post("/report/loan-export")
async def loan_export_upload(request: Request):
    """Bank uploads its loan export; balances at period end replace the amount granted in Template 3 stock."""
    from .loan_export import ExportError, parse
    sb = staff_bank(request)
    user = staff_user(request, sb)
    if not can(user, "report"):
        return _deny(request, "Only reporting users and admins can upload the loan export.")
    form = await request.form()
    f = form.get("file")
    if f is None or not getattr(f, "filename", ""):
        return RedirectResponse("/report?export_err=" + quote("The file is missing.") + "#export", status_code=303)
    try:
        balances, problems = parse(await f.read(), f.filename)
    except ExportError as e:
        return RedirectResponse("/report?export_err=" + quote(str(e)) + "#export", status_code=303)
    mine = {l.bank_ref.upper(): l for l, _, m in db.all_files() if m.get("bank") == sb["slug"]}
    matched = 0
    for ref, bal in balances.items():
        loan = mine.get(ref)
        if not loan:
            continue
        if bal > loan.amount_jod:
            problems.append(f"{ref}: balance above the amount granted, capped")
            bal = loan.amount_jod
        db.set_outstanding(loan.id, bal)
        matched += 1
    unmatched = sorted(r for r in balances if r not in mine)
    info = {"filename": Path(f.filename).name[:80], "at": date.today().isoformat(), "by": user["name"],
            "rows": len(balances), "matched": matched, "unmatched": unmatched[:20], "n_unmatched": len(unmatched),
            "problems": problems[:20]}
    ws.set_setting(f"export:{sb['slug']}", info)
    ws.log(sb["slug"], None, user["name"], user["role"], "Uploaded loan export",
           f"{matched} of {len(balances)} rows matched")
    return RedirectResponse("/report#export", status_code=303)


@app.get("/report/template3.xlsx")
def report_xlsx(request: Request, period_end: str | None = None, total: float | None = None,
                bank_name: str | None = None, assets: float | None = None):
    pe = date.fromisoformat(period_end) if period_end else date.today()
    sb = staff_bank(request)
    user = staff_user(request, sb)
    if not can(user, "report"):
        return _deny(request, "Only reporting users and admins can download Template 3.")
    ws.log(sb["slug"], None, user["name"], user["role"], "Downloaded Template 3", f"period end {pe}")
    total, assets, _ = report_defaults(total, assets)
    bank = bank_name or sb["name"]
    files = [f for f in db.all_files() if f[2].get("bank") == sb["slug"]]
    q = request.query_params
    other = _manual(other_green(sb["slug"], pe, assets)[0], assets, _num(q.get("other_stock")), _num(q.get("other_flow")))
    data = build_xlsx([(l, r) for l, r, _ in files], pe, total, bank, confirmed_ids(files), other, BRAND,
                      stock_jod=_num(q.get("b5")), flow_jod=_num(q.get("b6")))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="template3_{pe}.xlsx"'})


@app.get("/rules", response_class=HTMLResponse)
def rules(request: Request):
    return templates.TemplateResponse(request, "rules.html", {"activities": load_activities().values()})


@app.post("/admin/reset")
def reset(token: str = Form(...)):
    if token != os.environ.get("ADMIN_TOKEN", "") or not token:
        raise HTTPException(403)
    db.clear()
    return RedirectResponse("/", status_code=303)
