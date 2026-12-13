"""Mizan Green web app (FastAPI + Jinja, phone-first)."""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from . import db
from .engine import load_activities, screen, visible_activities
from .evidence import BANK_SIDE_FIELDS, file_state
from .suggest import suggestions
from .models import BorrowerType, LoanRequest, ScreeningResult
from .template3 import VERDICT_LABEL, build_xlsx, compute

BASE = Path(__file__).parent
templates = Jinja2Templates(directory=BASE / "templates")
templates.env.globals["VERDICT_LABEL"] = VERDICT_LABEL


def _lang_ctx(request):
    lang = request.cookies.get("lang", "en")
    from .i18n import make_t
    return {"lang": lang, "t": make_t(lang)}


templates.context_processors = [_lang_ctx]

app = FastAPI(title="Mizan Green")


@app.on_event("startup")
def _seed():
    from .demo import seed_if_empty
    seed_if_empty()

CBJ_SECTIONS = json.loads((BASE / "data" / "cbj_sections.json").read_text(encoding="utf-8"))["sections"]
GOVERNORATES = json.loads((BASE / "data" / "governorates.json").read_text(encoding="utf-8"))["governorates"]
PURPOSES = json.loads((BASE / "data" / "purposes.json").read_text(encoding="utf-8"))["purposes"]
BANKS = json.loads((BASE / "data" / "banks.json").read_text(encoding="utf-8"))["banks"]


def _bank(slug: str) -> dict:
    b = BANKS.get(slug)
    if not b:
        raise HTTPException(404, "Unknown bank link")
    return {"slug": slug, **b}


def offer_for(bank: dict, activity_id: str | None) -> dict:
    for p in bank["products"]:
        if activity_id in p["activities"]:
            return p
    return next(p for p in bank["products"] if "*" in p["activities"])


def _state(loan_id: int, res: ScreeningResult, meta: dict | None = None):
    meta = db.get_meta(loan_id) if meta is None else meta
    return file_state(load_activities().get(res.activity_id or ""), res, meta.get("checked", {}))


def confirmed_ids(files) -> set[int]:
    return {loan.id for loan, res, meta in files if _state(loan.id, res, meta).status == "confirmed"}


# Catalogue entries whose Green/Amber text points to a threshold table not in criteria_text.
PDF_TABLE_IDS = {"cat.agriculture.a4", "cat.manufacturing.a2", "cat.manufacturing.a3",
                 "cat.manufacturing.a4", "cat.manufacturing.a10"}


@app.get("/start", response_class=HTMLResponse)
def start(request: Request):
    return _start_page(request, None)


def _start_page(request: Request, bank: dict | None):
    """TurboTax-style guided screening: borrower first, then purpose, then activity.

    With a bank (its public link), the borrower fills it in: no loan reference, no CBJ
    sector, and bank-side checks (KYC / E&S) are left to the officer.
    """
    from .i18n import AR
    lang = request.cookies.get("lang", "en")
    guided, catalogue = visible_activities()
    order = [a.id for a in guided] + [a.id for v in catalogue.values() for a in v]
    acts = load_activities()
    payload = {
        "lang": lang, "t": AR if lang == "ar" else {}, "today": date.today().isoformat(),
        "sections": CBJ_SECTIONS, "governorates": GOVERNORATES, "order": order,
        "purposes": [p for p in PURPOSES if all(i in acts for i in p.get("suggest", []))] ,
        "activities": {i: {
            "name": acts[i].name, "name_ar": acts[i].name_ar, "sector": acts[i].sector, "tier": acts[i].tier,
            "description": acts[i].description, "criteria_text": acts[i].criteria_text,
            "source_ref": acts[i].source_ref, "needs_pdf_table": i in PDF_TABLE_IDS,
            "inputs": [f.model_dump() for f in acts[i].inputs
                       if not (bank and f.key in BANK_SIDE_FIELDS)]} for i in order},
        "bank": {"slug": bank["slug"], "name": bank["name"]} if bank else None,
    }
    return templates.TemplateResponse(request, "wizard.html", {"payload": payload, "bank": bank})


@app.get("/b/{slug}/start", response_class=HTMLResponse)
def bank_start(request: Request, slug: str):
    return _start_page(request, _bank(slug))


@app.post("/submit")
async def submit(request: Request):
    form = await request.form()
    purpose_type = form.get("purpose_type", "asset")
    act = load_activities().get(form.get("activity_id") or "") if purpose_type == "asset" else None
    answers = {}
    if act:
        for f in act.inputs:
            v = form.get("a_" + f.key)
            if f.type == "boolean":
                v = {"yes": True, "no": False}.get(v)
            answers[f.key] = v if v not in ("", None) else None
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    bank = _bank(form["bank"]) if form.get("bank") else None
    bank_ref = form.get("bank_ref") or ""
    if bank and not bank_ref:
        bank_ref = f"{bank['ref_prefix']}-{date.today():%y%m%d}-{len(db.all_loans()) + 1:03d}"
    loan = LoanRequest(
        bank_ref=bank_ref, borrower_name=form["borrower_name"], borrower_type=form["borrower_type"],
        activity_id=act.id if act else None, purpose_type=purpose_type if act or purpose_type != "asset" else "unknown",
        cbj_sector=cbj_sector or None, cbj_section=cbj_section or None, governorate=form.get("governorate") or None,
        amount_jod=float(form["amount_jod"]),
        eligible_amount_jod=float(form["eligible_amount_jod"]) if form.get("eligible_amount_jod") else None,
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None, answers=answers,
    )
    res = screen(loan)
    if bank:
        loan_id = db.save(loan, res, {"bank": bank["slug"], "channel": "borrower_link"})
        return RedirectResponse(f"/b/{bank['slug']}/loan/{loan_id}", status_code=303)
    return RedirectResponse(f"/loan/{db.save(loan, res)}", status_code=303)

# Grid emission factor: env var overrides the draft value in data/parameters.json.
_PARAMS = json.loads((BASE / "data" / "parameters.json").read_text(encoding="utf-8"))
_EF = _PARAMS["grid_ef_kg_per_kwh"]
GRID_EF = os.environ.get("GRID_EF_KG_PER_KWH") or _EF["value"]
GRID_EF_SOURCE = os.environ.get("GRID_EF_SOURCE") or (
    f"{_EF['verification']['status'].upper()}: {_EF['source_ref']}")


def impact(loan: LoanRequest) -> dict:
    a = loan.answers
    kwh = a.get("annual_generation_kwh") or a.get("annual_saving_kwh")
    if not kwh and a.get("baseline_kwh") and a.get("energy_reduction_pct"):
        kwh = float(a["baseline_kwh"]) * float(a["energy_reduction_pct"]) / 100
    if not kwh:
        return {}
    out = {"kwh": float(kwh)}
    if GRID_EF:
        out["tco2e"] = round(float(kwh) * float(GRID_EF) / 1000, 1)
        out["ef_source"] = GRID_EF_SOURCE
    return out


@app.get("/lang/{code}")
def set_lang(code: str, request: Request):
    r = RedirectResponse(request.headers.get("referer") or "/", status_code=303)
    r.set_cookie("lang", "ar" if code == "ar" else "en", max_age=3600 * 24 * 365)
    return r


@app.get("/healthz")
def healthz():
    return {"ok": True, "activities": len(load_activities())}


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    guided, catalogue = visible_activities()
    return templates.TemplateResponse(request, "home.html", {
        "activities": guided, "catalogue": catalogue, "activity_count": 51,
        "loans": db.all_loans()[:10],
    })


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
        bank_ref=form["bank_ref"], borrower_name=form["borrower_name"], borrower_type=form["borrower_type"],
        purpose_type=purpose, cbj_sector=cbj_sector or None, cbj_section=cbj_section or None,
        amount_jod=float(form["amount_jod"]),
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None,
    )
    res = screen(loan)
    loan_id = db.save(loan, res)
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
    act = load_activities().get(activity_id)
    if not act:
        raise HTTPException(404)
    form = await request.form()
    answers = {}
    for f in act.inputs:
        v = form.get(f.key)
        if f.type == "boolean":
            v = {"yes": True, "no": False}.get(v)  # unanswered -> None
        answers[f.key] = v if v not in ("", None) else None
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    loan = LoanRequest(
        bank_ref=form["bank_ref"], borrower_name=form["borrower_name"],
        borrower_type=form["borrower_type"], activity_id=activity_id,
        cbj_sector=cbj_sector or None, cbj_section=cbj_section or None,
        amount_jod=float(form["amount_jod"]),
        eligible_amount_jod=float(form["eligible_amount_jod"]) if form.get("eligible_amount_jod") else None,
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None, answers=answers,
    )
    res = screen(loan)
    loan_id = db.save(loan, res)
    return RedirectResponse(f"/loan/{loan_id}", status_code=303)


@app.post("/api/screen", response_model=ScreeningResult)
def api_screen(loan: LoanRequest):
    """JSON API: screen without saving (for bank system integration / tests)."""
    try:
        return screen(loan)
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.get("/loan/{loan_id}", response_class=HTMLResponse)
def loan_view(request: Request, loan_id: int):
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    loan, res = got
    act = load_activities().get(res.activity_id or "")
    meta = db.get_meta(loan_id)
    return templates.TemplateResponse(request, "result.html", {
        "loan": loan, "res": res, "act": act, "impact": impact(loan), "grid_ef": GRID_EF,
        "state": _state(loan_id, res, meta), "meta": meta, "tips": suggestions(loan, res),
        "home_bank": BANKS.get(meta.get("bank", "")),
    })


@app.post("/loan/{loan_id}/checks")
async def loan_checks(request: Request, loan_id: int):
    """Officer ticks each document as checked (grade C/D -> A/B)."""
    if not db.get(loan_id):
        raise HTTPException(404)
    form = await request.form()
    checked = {k[4:]: True for k in form if k.startswith("doc_")}
    changes = {"checked": checked}
    if form.get("action") == "to_credit":
        changes["to_credit_at"] = date.today().isoformat()
    db.update_meta(loan_id, **changes)
    return RedirectResponse(f"/loan/{loan_id}#docs", status_code=303)


@app.get("/officer", response_class=HTMLResponse)
def officer(request: Request):
    """Officer queue: files sent from the bank's link first, then every screening."""
    rows = []
    for loan, res, meta in db.all_files():
        st = _state(loan.id, res, meta)
        rows.append({"loan": loan, "res": res, "meta": meta, "state": st})
    incoming = [r for r in rows if r["meta"].get("sent_at")]
    incoming.sort(key=lambda r: r["meta"]["sent_at"], reverse=True)
    others = [r for r in rows if not r["meta"].get("sent_at")]
    return templates.TemplateResponse(request, "officer.html", {"incoming": incoming, "others": others})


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
    act = load_activities().get(res.activity_id or "")
    return templates.TemplateResponse(request, "bank_result.html", {
        "bank": bank, "loan": loan, "res": res, "act": act, "meta": meta,
        "state": _state(loan_id, res, meta), "offer": offer_for(bank, res.activity_id),
        "tips": suggestions(loan, res), "impact": impact(loan),
    })


@app.post("/b/{slug}/loan/{loan_id}/send")
def bank_send(slug: str, loan_id: int):
    _bank(slug)
    if db.get_meta(loan_id).get("bank") != slug:
        raise HTTPException(404)
    from datetime import datetime, UTC
    db.update_meta(loan_id, sent_at=datetime.now(UTC).isoformat(timespec="seconds"))
    return RedirectResponse(f"/b/{slug}/loan/{loan_id}", status_code=303)


@app.get("/report", response_class=HTMLResponse)
def report(request: Request, period_end: str | None = None, total: float | None = None,
           bank: str | None = None):
    pe = date.fromisoformat(period_end) if period_end else date.today()
    files = db.all_files()
    pairs = [(l, r) for l, r, _ in files]
    return templates.TemplateResponse(request, "report.html", {
        "f": compute(pairs, pe, total, confirmed_ids(files)), "pairs": pairs, "period_end": pe.isoformat(),
        "total": total, "bank": bank,
    })


@app.get("/report/template3.xlsx")
def report_xlsx(period_end: str | None = None, total: float | None = None, bank: str | None = None):
    pe = date.fromisoformat(period_end) if period_end else date.today()
    files = db.all_files()
    data = build_xlsx([(l, r) for l, r, _ in files], pe, total, bank, confirmed_ids(files))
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
