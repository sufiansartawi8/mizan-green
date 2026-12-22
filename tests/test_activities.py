from app.engine import load_activities, screen
from app.models import LoanRequest, Verdict


def mk(activity, **answers):
    return LoanRequest(bank_ref="X", borrower_name="B", borrower_type="sme",
                       activity_id=activity, amount_jod=10000, answers=answers)


def test_all_rule_files_load():
    acts = load_activities()
    assert {"energy.solar_pv", "construction.ee_equipment", "construction.building_retrofit",
            "transport.passenger_vehicles"} <= set(acts)
    for a in acts.values():
        fields = {f.key for f in a.inputs}
        assert all(c.field in fields for c in a.criteria), a.id


EE_OK = dict(equipment_type="LED or other efficient lighting",
             label_class="JSMO label: one of the two highest populated classes",
             no_fossil_lock_in=True, no_fossil_increase=True, water_fixtures="No water appliances", hazardous_ok=True,
             cd_waste="At least 40% by weight reused or recycled", climate_risk_screen=True,
             env_compliance=True, site_ok=True, timber_70="At least 70% recycled/reused or FSC/PEFC certified",
             mss_ok=True, proceeds_to_equipment=True)

RETRO_SMALL_AMBER = dict(certification="Lower rating or none", reduction_20="Yes, demonstrated",
                         reduction_method="Utility data adjusted for occupancy/weather (building < 1,000 m²)",
                         water_fixtures="No water appliances", hazardous_ok=True,
                         cd_waste="At least 40% by weight reused or recycled", climate_risk_screen=True,
                         env_compliance=True, mss_ok=True, proceeds_to_retrofit=True)

EV_OK = dict(vehicle_category="M1 passenger car", powertrain="Battery electric (BEV)", condition="New",
             type_approved=True, battery_eol=True, climate_risk_screen=True, env_compliance=True,
             mss_ok=True, proceeds_to_vehicle=True)


def test_ee_top_class_green_and_low_class_red():
    assert screen(mk("construction.ee_equipment", **EE_OK)).verdict == Verdict.green
    assert screen(mk("construction.ee_equipment", **{**EE_OK, "label_class": "JSMO label: lower class"})).verdict == Verdict.red
    assert screen(mk("construction.ee_equipment", **{**EE_OK, "no_fossil_increase": False})).verdict == Verdict.red


def test_retrofit_amber_green_red():
    assert screen(mk("construction.building_retrofit", **RETRO_SMALL_AMBER)).verdict == Verdict.amber
    green = {**RETRO_SMALL_AMBER, "certification": "Jordanian EPC A or A+ (RSS)",
             "reduction_20": "Not needed: Green certification achieved",
             "reduction_method": "Not needed: Green certification achieved"}
    assert screen(mk("construction.building_retrofit", **green)).verdict == Verdict.green
    big_bills = {**RETRO_SMALL_AMBER, "reduction_method": "Utility data only, building >= 1,000 m²"}
    assert screen(mk("construction.building_retrofit", **big_bills)).verdict == Verdict.red
    low = {**RETRO_SMALL_AMBER, "reduction_20": "No or not demonstrated"}
    assert screen(mk("construction.building_retrofit", **low)).verdict == Verdict.red


def test_vehicles():
    assert screen(mk("transport.passenger_vehicles", **EV_OK)).verdict == Verdict.green
    for change in [{"powertrain": "Hybrid (HEV)"}, {"powertrain": "Plug-in hybrid (PHEV)"},
                   {"vehicle_category": "Other (bus, truck, heavy vehicle)"}]:
        assert screen(mk("transport.passenger_vehicles", **{**EV_OK, **change})).verdict == Verdict.red, change


def test_catalogue_loads_and_twins_hidden():
    from app.engine import visible_activities
    acts = load_activities()
    assert sum(a.tier == "catalogue" for a in acts.values()) == 51
    guided, cat = visible_activities()
    shown = {a.id for v in cat.values() for a in v}
    assert "cat.energy.a1" not in shown and "cat.agriculture.a1" in shown
    assert len(shown) == 45  # 51 minus 6 guided twins


def test_catalogue_screen_outcomes():
    a = load_activities()["cat.agriculture.a1"]
    sel = next(f for f in a.inputs if f.key == "sc_outcome")
    green = next(o for o in sel.options if "Green" in o)
    r = screen(mk("cat.agriculture.a1", sc_outcome=green, dnsh_ok=True, mss_ok=True))
    assert r.verdict == Verdict.green
    r = screen(mk("cat.agriculture.a1", sc_outcome=green, dnsh_ok=False, mss_ok=True))
    assert r.verdict == Verdict.red


def test_demo_cases(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "d.db"))
    from app import db
    from app.demo import seed_if_empty
    assert seed_if_empty() == 15
    got = {l.bank_ref: r.verdict.value for l, r in db.all_loans() if l.bank_ref.startswith("DEMO")}
    assert got == {"DEMO-09": "out_of_scope", "DEMO-10": "green", "DEMO-01": "green", "DEMO-02": "green", "DEMO-03": "red", "DEMO-04": "green",
                   "DEMO-05": "red", "DEMO-06": "green", "DEMO-07": "amber", "DEMO-08": "red"}
    assert seed_if_empty() == 0


def test_arabic_ui(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "a.db"))
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        c.cookies.set("lang", "ar")
        r = c.get("/")
        assert 'dir="rtl"' in r.text and "فيرديت" in r.text      # brand renamed to Verdit, 22 Dec 2026
        assert c.get("/start").status_code == 200
        assert c.get("/screen/energy.solar_pv").status_code == 200
        assert c.get("/loan/1").status_code == 200
        assert c.get("/report").status_code == 200
        assert c.get("/rules").status_code == 200


def test_green_score():
    g = screen(mk("transport.passenger_vehicles", **EV_OK))
    assert g.green_score == 100
    assert screen(mk("transport.passenger_vehicles", **{**EV_OK, "powertrain": "Hybrid (HEV)"})).green_score == 0
    a = screen(mk("construction.building_retrofit", **RETRO_SMALL_AMBER))
    assert 0 < a.green_score < 100
    assert screen(mk("transport.passenger_vehicles", **{**EV_OK, "mss_ok": None})).green_score is None


def test_triage_out_of_scope_and_unknown():
    gen = LoanRequest(bank_ref="W", borrower_name="B", borrower_type="sme", purpose_type="general", amount_jod=50000)
    assert screen(gen).verdict == Verdict.out_of_scope
    unk = LoanRequest(bank_ref="U", borrower_name="B", borrower_type="sme", purpose_type="unknown", amount_jod=50000)
    assert screen(unk).verdict == Verdict.insufficient


def test_eligible_amount_split_in_template3():
    from datetime import date
    from app.template3 import compute
    l = mk("transport.passenger_vehicles", **EV_OK)
    l.amount_jod, l.eligible_amount_jod, l.granted_on = 40000, 30000, date(2026, 12, 1)
    f = compute([(l, screen(l))], date(2026, 12, 31))
    assert f.flow_jod == 30000 and f.stock_jod == 30000


def test_faq_examples_regression():
    """Official JNGT FAQs v8 worked examples (rules/tests/faq_examples.json, methodology thread)."""
    import json
    from pathlib import Path
    p = Path("/mnt/project-files/rules/tests/faq_examples.json")
    if not p.exists():
        import pytest; pytest.skip("FAQ examples not available")
    cases = [c for c in json.loads(p.read_text())["cases"] if c.get("answers")]
    acts = load_activities()
    ran = 0
    for c in cases:
        if c["activity_id"] not in acts:
            continue
        r = screen(mk(c["activity_id"], **c["answers"]))
        assert r.verdict.value == c["expected_verdict"], (c["id"], r.verdict.value)
        ran += 1
    assert ran >= 5


def test_training_cases_regression():
    import json
    from pathlib import Path
    p = Path("/mnt/project-files/rules/tests/training_cases.json")
    if not p.exists():
        import pytest; pytest.skip("training cases not available")
    cases = [c for c in json.loads(p.read_text())["cases"] if c.get("answers")]
    acts = load_activities()
    for c in cases:
        if c["activity_id"] not in acts:
            continue
        r = screen(mk(c["activity_id"], **c["answers"]))
        assert r.verdict.value == c["expected_verdict"], (c["id"], r.verdict.value)
    assert len(cases) >= 11


def test_triage_web(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "w.db"))
    monkeypatch.setenv("DEMO_SEED", "0")
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        assert c.get("/new").status_code == 200
        assert c.get("/start").status_code == 200
        r = c.post("/submit", data={"borrower_type": "individual", "borrower_name": "H", "bank_ref": "Z1",
                                    "amount_jod": "28000", "purpose_type": "asset", "activity_id": "transport.passenger_vehicles",
                                    "governorate": "Irbid Governorate", "a_vehicle_category": "M1 passenger car",
                                    "a_powertrain": "Battery electric (BEV)", "a_condition": "New", "a_type_approved": "yes",
                                    "a_battery_eol": "yes", "a_mss_ok": "yes", "a_proceeds_to_vehicle": "yes"})
        assert r.status_code == 200 and "Provisional Green" in r.text
        r = c.post("/submit", data={"borrower_type": "sme", "borrower_name": "W", "bank_ref": "Z2",
                                    "amount_jod": "5000", "purpose_type": "general"})
        assert "Out of scope" in r.text
        r = c.post("/new", data={"purpose_type": "asset", "activity_id": "energy.solar_pv"})
        assert r.status_code == 200 and "/screen/energy.solar_pv" in str(r.url)
        r = c.post("/new", data={"purpose_type": "general", "bank_ref": "WC1", "borrower_name": "X",
                                 "borrower_type": "sme", "amount_jod": "20000"})
        assert r.status_code == 200 and "Out of scope" in r.text


def test_bank_flow(tmp_path, monkeypatch):
    """Demo Bank link -> borrower result with offer card -> Send to my bank -> officer queue."""
    import re
    from fastapi.testclient import TestClient
    monkeypatch.setenv("DEMO_SEED", "0")
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "b.db"))
    from app.main import app
    from app.demo import SOLAR_OK
    with TestClient(app) as c:
        assert c.get("/b/demo-bank").status_code == 200
        assert c.get("/b/demo-bank/qr.svg").text.lstrip().startswith("<?xml")
        w = c.get("/b/demo-bank/start").text
        assert '"slug": "demo-bank"' in w and '"key": "mss_ok"' not in w   # bank-side check not asked
        assert c.get("/b/nope").status_code == 404
        data = {"bank": "demo-bank", "borrower_name": "Test SME", "borrower_type": "sme", "amount_jod": "30000",
                "purpose_type": "asset", "activity_id": "energy.solar_pv"}
        data |= {"a_" + k: ("yes" if v is True else v) for k, v in SOLAR_OK.items() if k not in ("grid_permit", "mss_ok")}
        r = c.post("/submit", data=data, follow_redirects=True)
        assert "/b/demo-bank/loan/1" in str(r.url)
        assert "Green score" in r.text and "Solar Loan" in r.text and "Send to" in r.text and "+" in r.text
        assert "Distribution company approval" in r.text           # missing grid approval listed (grade D)
        r = c.post("/b/demo-bank/loan/1/send", data={"contact": "0790000000"}, follow_redirects=True)
        assert "Your request is with" in r.text and 'name="contact"' not in r.text and "DB-" in r.text
        q = c.get("/officer").text
        assert 'New <span class="ct">1</span>' in q and "Test SME" in q
        f = c.get("/loan/1").text
        assert "Approved subject to:" in f and "from the Demo Bank borrower link" in f
        assert c.get("/b/demo-bank/loan/999").status_code == 404


def test_suggestions():
    from app.engine import screen
    from app.models import LoanRequest
    from app.suggest import suggestions
    from app.demo import EV_OK, RETRO_AMBER
    hy = LoanRequest(bank_ref="H", borrower_name="x", borrower_type="individual",
                     activity_id="transport.passenger_vehicles", amount_jod=1, answers={**EV_OK, "powertrain": "Hybrid (HEV)"})
    tips = suggestions(hy, screen(hy))
    assert any("battery-electric" in t["text"] and "p.101" in t["source"] for t in tips)
    assert not any("ban" in t["text"].lower() for t in tips)
    rt = LoanRequest(bank_ref="R", borrower_name="x", borrower_type="sme", activity_id="construction.building_retrofit",
                     amount_jod=1, answers={**RETRO_AMBER, "reduction_20": "No or not demonstrated", "energy_reduction_pct": 15})
    tips = suggestions(rt, screen(rt))
    assert any("saves 15%" in t["text"] and "20%" in t["text"] for t in tips)


def test_workflow_pages(tmp_path, monkeypatch):
    """Every page on the home workflow map opens with demo data; lapsed loans leave Template 3."""
    import re
    from fastapi.testclient import TestClient
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "w.db"))
    from app.main import app
    with TestClient(app) as c:
        c.cookies.set("lang", "en")
        home = c.get("/").text
        links = {u for u in re.findall(r'href="(/[^"#]*)"', home) if not u.startswith("/lang/")}
        links |= {"/dashboard", "/officer", "/report", "/portfolio", "/start", "/track", "/rules"}
        for u in links:
            assert c.get(u).status_code == 200, u
        from app import db as _db
        home = "".join(f"/loan/{l.id}/track" for l, _, _ in _db.all_files() if l.bank_ref.endswith("-101"))
        rep = c.get("/report?bank=olive-bank").text
        assert "Where each cell comes from" in rep and "Lapsed: proof not delivered" in rep
        assert "Madaba Olive Press" in c.get("/portfolio").text
        # borrower uploads a photo; officer sees it as received, to verify
        sid = int(re.search(r'/loan/(\d+)/track', home).group(1))
        ref = re.search(r'DB-\d+-101', c.get(f"/loan/{sid}").text).group(0)
        assert "/track" in str(c.get(f"/b/demo-bank/loan/{sid}/docs").url)        # no code yet: no access
        assert "not recognised" in c.post("/track", data={"ref": ref, "code": "000000"}, follow_redirects=True).text
        r = c.post("/track", data={"ref": ref, "code": "123456"}, follow_redirects=True)
        assert f"/b/demo-bank/loan/{sid}" in str(r.url) and "Your request is with" in r.text
        page = c.get(f"/b/demo-bank/loan/{sid}/docs").text
        key = re.search(r'name="doc_key" value="([^"]+)"', page).group(1)
        r = c.post(f"/b/demo-bank/loan/{sid}/docs", data={"doc_key": key},
                   files={"file": ("quote.jpg", b"\xff\xd8\xff fake", "image/jpeg")}, follow_redirects=True)
        assert "quote.jpg" in r.text
        bad = c.post(f"/b/demo-bank/loan/{sid}/docs", data={"doc_key": key},
                     files={"file": ("x.html", b"<script>", "text/html")}, follow_redirects=True)
        assert "under 5 MB" in bad.text
        f = c.get(f"/loan/{sid}").text
        assert "Received, to verify" in f and "/upload/" in f
        up = re.search(r'/upload/(\d+)', f).group(0)
        assert c.get(up).headers["content-type"] == "image/jpeg"
        r = c.post(f"/loan/{sid}/track", data={"action": "disburse"}, follow_redirects=True)
        assert "Missing proof due by" in r.text


def test_marketplace(tmp_path, monkeypatch):
    """One link: SME gets a green score, compares matching banks' offers, sends to one; only that bank sees it."""
    from fastapi.testclient import TestClient
    monkeypatch.setenv("DEMO_SEED", "0")
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "m.db"))
    from app.main import app
    from app.demo import EV_OK
    with TestClient(app) as c:
        c.cookies.set("lang", "en")
        assert "Find out if your project qualifies" in c.get("/apply").text
        data = {"borrower": "1", "borrower_name": "Quote SME", "borrower_type": "sme", "amount_jod": "20000",
                "purpose_type": "asset", "activity_id": "transport.passenger_vehicles"}
        data |= {"a_" + k: ("yes" if v is True else v) for k, v in EV_OK.items() if k != "mss_ok"}
        r = c.post("/submit", data=data, files={"quote": ("quote.pdf", b"%PDF-1.4 demo", "application/pdf")},
                   follow_redirects=True)
        assert "/my/1" in str(r.url) and "quote.pdf" in r.text and "Green score" in r.text
        assert "Juniper Bank" in r.text and "Green Car Loan" in r.text
        assert "Basalt Bank" not in r.text                     # Basalt has no car loan: not a match
        import re
        ref = re.search(r'class="ref">([A-Z]+-\d{6}-[0-9A-Z]{4})<', r.text).group(1)   # generated, never typed
        assert ref.startswith("MG-")
        assert "Questions still open" in r.text                # mss_ok was left as "Not sure yet"
        r = c.post("/my/1/send", data={"bank": "juniper-bank"}, follow_redirects=True)
        assert "Tick at least one bank" in r.text              # contact missing
        offers = re.findall(r'name="bank" value="([a-z-]+)"', r.text)
        assert len(offers) >= 2
        r = c.post("/my/1/send", data={"bank": offers[:2], "contact": "sme@example.com"}, follow_redirects=True)
        assert "Your banks" in r.text and r.text.count("Received.") == 2      # two banks at once
        other = next(o for o in offers if o != "juniper-bank")
        assert "Quote SME" in c.get("/officer?bank=juniper-bank").text
        assert ("Quote SME" in c.get(f"/officer?bank={other}").text) == (other in offers[:2])
        assert "Quote SME" not in c.get("/officer?bank=basalt-bank").text
        assert "Quote SME" in c.get("/dashboard?bank=juniper-bank").text
        # the SME settles the open question: both bank copies are screened again
        r = c.post("/my/1/answers", data={"a_mss_ok": "yes"}, follow_redirects=True)
        assert "Questions still open" not in r.text
        # one upload reaches both banks
        from app import applications as apps, db
        key = next(iter(db.uploads_for(1)))
        c.post("/my/1/docs", data={"doc_key": key}, files={"file": ("id.png", b"x", "image/png")})
        assert all(len(db.uploads_for(l.id)[key]) == 2 for l, _, _ in apps.files(1)) and len(apps.files(1)) == 2
        # same reference and code open the dashboard from another browser
        code = db.get_meta(1)["sme_code"]
        c.cookies.clear(); c.cookies.set("lang", "en")
        assert "/track" in str(c.get("/my/1", follow_redirects=True).url)
        assert "/my/1" in str(c.post("/track", data={"ref": ref, "code": code}, follow_redirects=True).url)
        f = c.get("/loan/1").text
        assert "quote.pdf" in f and "Received, to verify" in f


def test_workspace_roles_and_log(tmp_path, monkeypatch):
    """Named users per bank; officers move tickets, reporting downloads Template 3; every action logged."""
    import re
    from fastapi.testclient import TestClient
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "r.db"))
    from app.main import app
    from app import workspace as ws
    with TestClient(app) as c:
        c.cookies.set("lang", "en")
        us = {u["role"]: u["id"] for u in ws.users("demo-bank")}
        q = c.get(f"/officer?user={us['officer']}").text
        lid = int(re.search(r'href="/loan/(\d+)"', q).group(1))
        r = c.post(f"/loan/{lid}/ticket", data={"status": "docs_missing", "note": "need grid approval"},
                   follow_redirects=True)
        assert "Docs missing" in r.text and "Omar (loan officer)" in r.text and "need grid approval" in r.text
        x = c.get("/report/template3.xlsx")
        assert "Not allowed for this role" in x.text                       # officer cannot download
        c.get(f"/officer?user={us['reporting']}")
        assert c.get("/report/template3.xlsx").content[:2] == b"PK"
        r = c.post(f"/loan/{lid}/ticket", data={"status": "approved"}, follow_redirects=True)
        assert "Not allowed for this role" in r.text                       # reporting cannot approve
        assert "Not allowed" in c.get("/admin").text
        c.get(f"/officer?user={us['admin']}")
        c.post("/admin", data={"what": "user", "name": "Sami", "role": "officer"})
        c.post("/admin", data={"what": "bank", "tagline": "New tagline", "p0_name": "Sun Loan", "p0_tenor": "96"})
        a = c.get("/admin").text
        assert "Sami" in a and "New tagline" in a and "Sun Loan" in a
        assert "Added user" in a and "Downloaded Template 3" in a and "Hala (reporting)" in a


def test_memo_demo_and_loan_export(tmp_path, monkeypatch):
    """Screening memo, scripted demo with reset, and the loan export that feeds Template 3 stock."""
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "x.db"))
    import importlib
    from app import db
    importlib.reload(db)
    from fastapi.testclient import TestClient
    import app.main as m
    m.db.DB_PATH = str(tmp_path / "x.db")
    with TestClient(m.app) as c:
        files = [(l, r, meta) for l, r, meta in m.db.all_files() if meta.get("bank") == "demo-bank"]
        loan = next(l for l, _, _ in files if l.bank_ref == "DEMO-01")
        memo = c.get(f"/loan/{loan.id}/memo?bank=demo-bank").text
        assert "Criteria and sources" in memo and "JNGT printed p.74" in memo and "Documents verified by" in memo
        assert "The SME workflow" in c.get("/demo").text

        hala = next(u for u in m.ws.users("demo-bank") if u["role"] == "reporting")
        before = c.get(f"/report?bank=demo-bank&user={hala['id']}").text
        assert "Amount granted" in before
        csv = f"Loan Ref;Outstanding Balance\n{loan.bank_ref};50,000\nNOPE-1;10\n{loan.bank_ref}X;abc\n"
        r = c.post("/report/loan-export", files={"file": ("export.csv", csv.encode(), "text/csv")})
        assert r.status_code == 200 and "1 / 2" in r.text and "NOPE-1" in r.text
        assert m.db.get(loan.id)[0].outstanding_jod == 50000
        bad = c.post("/report/loan-export", files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")})
        assert "needs a loan reference column" in bad.text

        n = len(m.db.all_files())
        c.post("/report/loan-export", files={"file": ("export.csv", csv.encode(), "text/csv")})
        assert c.post("/demo/reset").status_code == 200
        assert len(m.db.all_files()) == n and m.db.get(loan.id)[0].outstanding_jod is None


def test_workflow_example_runs_a_to_z(tmp_path, monkeypatch):
    """One generated example goes send -> upload -> verify -> sign-off -> approve -> disburse and lands in Template 3."""
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "wf.db"))
    import importlib
    from app import db
    importlib.reload(db)
    from fastapi.testclient import TestClient
    import app.main as m
    m.db.DB_PATH = str(tmp_path / "wf.db")
    from app import workflow as wf
    with TestClient(m.app) as c:
        for side in ("sme", "bank"):
            assert "Generate an example request" in c.get(f"/workflow/{side}").text
        assert c.post("/workflow/new", data={"side": "sme"}).status_code == 200
        loan_id = int(c.cookies.get("wf_loan"))
        x = wf.view(loan_id)
        assert x["loan"].borrower_name == "Jabal Amman Bakery" and not x["sent"] and not x["counted"]
        for step in ("send", "upload", "verify", "signoff", "approve", "disburse"):
            if step == "signoff":
                assert wf.view(loan_id)["awaiting"] and not wf.view(loan_id)["counted"]   # one key is not enough
            assert c.post("/workflow/advance", data={"side": "bank", "step": step}).status_code == 200
            for side in ("sme", "bank"):
                assert c.get(f"/workflow/{side}").status_code == 200
        x = wf.view(loan_id)
        assert x["sent"] and x["verified"] and x["signed"] and x["approved"] and x["disbursed"] and x["counted"]
        slug = x["meta"]["bank"]
        assert x["loan"].bank_ref in c.get(f"/report?bank={slug}").text
        assert x["loan"].bank_ref in c.get(f"/officer?bank={slug}&status=all").text


def test_tabs_tickets_and_example_book(tmp_path, monkeypatch):
    """Home/Users/Banks tabs; open and closed tickets; example book; one-click Template 3."""
    from fastapi.testclient import TestClient
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "t.db"))
    from app.main import app
    from app import workflow as wf, db
    with TestClient(app) as c:
        c.cookies.set("lang", "en")
        home = c.get("/").text
        assert 'href="/dashboard"' in home and 'href="/suppliers"' in home and "Start a project" in home
        c.post("/workflow/new", data={"side": "sme"})
        lid = int(c.cookies.get("wf_loan"))
        for step in ("send", "upload", "verify", "approve"):
            c.post("/workflow/advance", data={"side": "bank", "step": step})
        slug = db.get_meta(lid)["bank"]
        name = wf.view(lid)["loan"].borrower_name
        assert name in c.get(f"/officer?bank={slug}&status=closed").text
        assert name not in c.get(f"/officer?bank={slug}&status=open").text
        assert "by activity" not in c.get(f"/report?bank={slug}").text       # only the official Template 3
        assert c.get("/report/by-activity.xlsx").status_code == 404
        # the example book gives every bank a year of lending, and Template 3 downloads in one click
        assert len(db.all_files()) >= 55
        for b in ("demo-bank", "juniper-bank", "basalt-bank", "olive-bank"):
            d = c.get(f"/dashboard?bank={b}").text
            assert "Confirmed lending paid out per month" in d and "Download Template 3" in d
        x = c.get("/report/template3.xlsx?bank=demo-bank")
        assert x.status_code == 200 and x.content[:2] == b"PK"
