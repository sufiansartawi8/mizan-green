"""Read a bank's loan export (CSV or XLSX) and return balances by loan reference.

Template 3 stock is the outstanding balance of aligned facilities at period end. The tool
only knows the amount granted, so the bank uploads an export from its core banking system:
one row per loan, a reference column and an outstanding-balance column. Column names are
matched loosely because every core system names them differently.
"""
from __future__ import annotations

import csv
import io

REF_NAMES = {"bank_ref", "ref", "reference", "loan_ref", "loan_reference", "loan_id", "facility_ref",
             "account", "account_no", "رقم_القرض", "المرجع", "الرقم_المرجعي"}
BAL_NAMES = {"outstanding_jod", "outstanding", "outstanding_balance", "balance", "balance_jod",
             "principal_outstanding", "الرصيد", "الرصيد_القائم"}
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 20000


class ExportError(ValueError):
    pass


def _norm(h) -> str:
    return str(h or "").strip().lower().replace(" ", "_").replace("-", "_")


def _rows(data: bytes, filename: str) -> list[list]:
    if filename.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        try:
            ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
        except Exception as e:  # not a workbook
            raise ExportError("The file is not a readable Excel workbook.") from e
        return [list(r) for r in ws.iter_rows(values_only=True, max_row=MAX_ROWS + 1)]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1256", errors="replace")   # Arabic Windows exports
    sample = text[:2000]
    delim = ";" if sample.count(";") > sample.count(",") else ("\t" if sample.count("\t") > sample.count(",") else ",")
    return [r for r in csv.reader(io.StringIO(text), delimiter=delim)][:MAX_ROWS + 1]


def parse(data: bytes, filename: str) -> tuple[dict[str, float], list[str]]:
    """-> ({reference: outstanding}, [problems]). Raises ExportError when the file cannot be used."""
    if len(data) > MAX_BYTES:
        raise ExportError("The file is larger than 2 MB.")
    rows = [r for r in _rows(data, filename) if r and any(str(c or "").strip() for c in r)]
    if len(rows) < 2:
        raise ExportError("The file has no data rows.")
    head = [_norm(h) for h in rows[0]]
    ref_i = next((i for i, h in enumerate(head) if h in REF_NAMES), None)
    bal_i = next((i for i, h in enumerate(head) if h in BAL_NAMES), None)
    if ref_i is None or bal_i is None:
        raise ExportError("The file needs a loan reference column and an outstanding balance column.")
    out: dict[str, float] = {}
    problems: list[str] = []
    for n, r in enumerate(rows[1:], start=2):
        ref = str(r[ref_i] if ref_i < len(r) else "").strip().upper()
        raw = r[bal_i] if bal_i < len(r) else ""
        if not ref:
            continue
        try:
            val = float(raw) if isinstance(raw, (int, float)) else float(str(raw).replace(",", "").strip())
            if val < 0:
                raise ValueError
        except (TypeError, ValueError):
            problems.append(f"row {n}: balance not a number")
            continue
        if ref in out:
            problems.append(f"row {n}: duplicate reference {ref}")
        out[ref] = val
    return out, problems
