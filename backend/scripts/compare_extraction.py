"""Score the app's real extraction on the five sample quotes, N runs each.

Usage (from backend/, OPENAI_API_KEY exported):
  VARIANT=current|pypdf_default|poppler_layout|poppler_raw|both \
  PYTHONPATH=. .venv/bin/python scripts/compare_extraction.py <temperature> <runs> [model]
Checks vendor, tax ID, excluded optional rows and the set of line totals. Single-threaded because
the in-memory SQLite database is shared. Results: benchmarks/extraction-model-comparison.md.
"""
import re, sys, json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db.base import Base
from app import models  # noqa
from app.seed import seed_commodity_groups
from app.services import extraction
from app.services.pdf import extract_text
from openai.resources.chat.completions import Completions

temp = float(sys.argv[1]); n = int(sys.argv[2])
extra = {"model": sys.argv[3]} if len(sys.argv) > 3 else {}
engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
Base.metadata.create_all(engine)
S = sessionmaker(bind=engine)
with S() as s: seed_commodity_groups(s); s.commit()

Q = {  # file -> (vendor regex, excluded-line regex or None, tax id digits)
 "QT-4120-Cust-14918.pdf": (r"greenmantle", r"vertical|alternative", "853252405"),
 "QT-OF2312380-Cust-57692.pdf": (r"verdeform|bloomcraft", r"moss duo|surcharge", None),
 "QuoteA0492_23.Pdf": (r"hollis", r"ball moss only|forest moss throughout|alternative", "941985704"),
 "Quote_1__Lio_Technologies_Inc__1x_MBA___2214703918.pdf": (r"apple", None, "942404110"),
 "Quote_Hartwell_Cleveland_ACME_Grinding_Machine.pdf": (r"hartwell", None, None),
}
LINES = {
 "QT-4120-Cust-14918.pdf": [715.26, 622.0],
 "QT-OF2312380-Cust-57692.pdf": [716.56, 120.49, 350.0],
 "QuoteA0492_23.Pdf": [1560.0, 320.0],
 "Quote_1__Lio_Technologies_Inc__1x_MBA___2214703918.pdf": [1409.06],
 "Quote_Hartwell_Cleveland_ACME_Grinding_Machine.pdf": [15000.0, 2000.0],
}
orig = Completions.create
def create(self, *a, **k):
    k["temperature"] = temp; k.update(extra); return orig(self, *a, **k)

import os, subprocess, io
from pypdf import PdfReader
VARIANT = os.environ.get("VARIANT", "current")
def get_text(path):
    if VARIANT == "current": return extract_text(path.read_bytes())
    if VARIANT == "pypdf_default":
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(path.read_bytes())).pages)
    if VARIANT == "poppler_layout":
        return subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True).stdout
    if VARIANT == "poppler_raw":
        return subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True).stdout
    if VARIANT == "both":
        d = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(path.read_bytes())).pages)
        return "[Reading-order text]\n" + d + "\n\n[Same document with page layout preserved]\n" + extract_text(path.read_bytes())
    raise SystemExit(VARIANT)

def run(job):
    f, i = job
    text = get_text(Path("../data/quotes", f))
    with S() as db:
        r = extraction.extract_vendor_data(text, db)
    if not r.success: return f, i, ["ERR " + str(r.error)[:60]]
    d = r.data; vend, exc, tax = Q[f]; bad = []
    if not re.search(vend, d.vendor_name, re.I): bad.append(f"vendor={d.vendor_name}")
    if exc:
        for l in d.order_lines:
            if re.search(exc, l.position_description, re.I): bad.append(f"extra={l.position_description[:30]}")
    got = sorted(round(float(l.total_price), 2) for l in d.order_lines)
    if got != sorted(LINES[f]): bad.append(f"lines={got}")
    if tax and re.sub(r"\D", "", d.vat_id or "") != tax: bad.append(f"tax={d.vat_id}")
    return f, i, bad

with patch.object(Completions, "create", create):
    with ThreadPoolExecutor(1) as ex:
        res = list(ex.map(run, [(f, i) for f in Q for i in range(n)]))
for f in Q:
    rows = [b for ff, i, b in res if ff == f]
    print(f"{f[:28]:28} clean {sum(not b for b in rows)}/{n}", sorted({x for b in rows for x in b}))
