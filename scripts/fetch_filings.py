"""Download the nine 10-Ks (FinanceBench copies of the SEC filings) and check each against its pinned SHA-256."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cvm.data.sources import FILINGS, fetch_filing  # noqa: E402

for f in FILINGS:
    fetch_filing(f)
    print(f"{f.doc_id}: ok (filed {f.filed})")
