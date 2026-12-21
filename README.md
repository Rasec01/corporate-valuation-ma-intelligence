# Corporate Valuation & M&A Intelligence

Valuation and transaction analysis in which every historical figure is cited to the filing it came from, the model
is written to Excel with live formulas, and each method is checked against an outside benchmark.

The worked case is **Microsoft's acquisition of Activision Blizzard**: announced on 18 January 2022 at $95.00 per
share in cash ($68.7bn including Activision's net cash), a 45.3% premium to the last close, and completed on
13 October 2023 for $75.4bn. The project values Activision as of 14 January 2022 using only what was public that
day, estimates what the deal would do to Microsoft's earnings, and compares both with what happened.
The plan is in [`docs/DESIGN.md`](docs/DESIGN.md).

## Status

| Step | Module | State |
|---|---|---|
| 1 | Cited historical data: panel, restatements, as-of views, DuckDB store, SEC XBRL cross-check, Q3 2021 interim figures | **done** |
| 2 | Three-statement forecast, Excel model with live formulas | next |
| 3 | DCF, WACC, trading comparables, sensitivity; benchmarked against the merger-proxy fairness analysis | planned |
| 4 | Accretion/dilution, premium, financing, purchase-price allocation; checked against Microsoft's reported figures | planned |
| 5 | Investment memorandum | planned |

## Step 1: the cited panel

Nine 10-Ks (Activision 2019–2022, Microsoft FY2019–FY2023) are read by
[ai-financial-due-diligence](https://github.com/Rasec01/ai-financial-due-diligence), which extracts the three
statements, cites every value to its page and line, and checks the accounting identities.

```
$ python -m cvm panel
811 cited values from 9 filings -> data/panel.duckdb
identity checks: 115 passed, 0 failed, 8 not applicable
company-years reported in more than one filing: 282, identical in each: 282, different: 0
```

- **Cross-filing agreement.** Each 10-K repeats one or two earlier years, so 282 company-years were extracted
  independently from two or three different documents. All 282 agree exactly (per-share figures to half a cent).
  An extraction error would have to repeat identically in separate filings to pass this check; it also shows that
  neither company restated these figures.
- **No look-ahead.** Every value carries its filing date. `python -m cvm show ATVI --as-of 2022-01-14` returns the
  panel as it stood before the announcement: Activision's 2021 10-K was filed on 25 February 2022, so its figures
  are not in that view.
- **SEC XBRL cross-check: 318 of 318.** Every value extracted from a 10-K is compared with the XBRL that the same
  10-K filed with the SEC (matched by filing date and fiscal year-end). All 148 Activision and 170 Microsoft values
  agree exactly. Not comparable: Microsoft's "Depreciation, amortization, and other" (15 values), which it files
  under its own tag, outside the standard taxonomy the SEC's company-facts service publishes. Run it yourself with
  `python -m cvm xbrl-check ATVI` (needs `SEC_USER_AGENT` set to your name and email, as the SEC requires).
- **A restatement the filings alone cannot show.** Activision's 2018 figures as first reported in XBRL (2018 10-K)
  differ from the 2018 column of every later 10-K, e.g. net income $1,813m first, $1,848m afterwards. The panel uses
  the later figures; the 2018 10-K is outside the filing set.
- **Interim figures for the valuation date.** Activision's Q3 2021 10-Q (filed 2 November 2021) is the latest report
  before 14 January 2022. Its XBRL facts are kept in `data/external/` with their accession number, and
  `cvm.data.interim.ttm` gives trailing-twelve-month figures to September 2021 (revenue $9,052m, operating income
  $3,173m) with the three inputs behind each.
- **Store.** `data/panel.duckdb` holds the filings, every observation with its citation, the identity checks, and a
  `latest` view; `store.as_of_sql(date)` gives the panel on any date.

Running the extractor on these filings for the first time found six gaps in it (for example "INCOME STATEMENTS"
titles and negatives printed as "(43,935 )"). They were fixed in ai-financial-due-diligence with regression tests
before this project relied on it.

## Quick start

```bash
pip install -r requirements.txt
python scripts/fetch_filings.py          # downloads the 9 filings and checks their SHA-256
python -m cvm panel
python -m cvm show ATVI --as-of 2022-01-14
pytest -q
```

## Data

The filings are SEC 10-Ks as distributed by [FinanceBench](https://github.com/patronus-ai/financebench), pinned by
SHA-256 in `cvm/data/sources.py` with their filing dates. Deal terms are from Microsoft's announcement of
18 January 2022, Activision's merger proxy, and Microsoft's FY2024 10-K.

## License

MIT for the code. The filings are public SEC documents.
