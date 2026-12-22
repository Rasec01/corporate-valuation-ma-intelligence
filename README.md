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
| 2 | Three-statement forecast by segment, Excel model with live formulas | **done** |
| 3 | WACC, DCF, multiples, sensitivity; benchmarked against the merger-proxy fairness analysis | **done** |
| 4 | Accretion/dilution, premium, financing, purchase-price allocation; checked against Microsoft's reported figures | next |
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

## Step 2: the forecast

```
$ python -m cvm model --check
                    2018A  2019A  2020A  2021E  2022E  2023E   2024E   2025E   2026E
Total net revenues  7,500  6,489  8,086  8,660  8,956  9,638  10,077  10,410  10,723
Operating income    1,988  1,607  2,734  3,076  3,105  3,341   3,493   3,609   3,717
Operating margin    26.5%  24.8%  33.8%  35.5%  34.7%  34.7%   34.7%   34.7%   34.7%
Net income          1,848  1,503  2,197  2,529  2,541  2,745   2,878   2,981   3,078
Diluted EPS ($)      2.40   1.95   2.82   3.23   3.24   3.50    3.67    3.80    3.92
Free cash flow                           2,978  2,844  3,114   3,230   3,332   3,436
2021E vs company outlook: revenue +0m, EPS -0.04; balance sheet balances (max gap 1.1e-11)
workbook with live formulas -> outputs/ATVI_model.xlsx
recalculated in LibreOffice: 539 formula cells, largest relative difference from Python 1.1e-11
```

- **Revenue by segment.** Activision, Blizzard and King grow at year-by-year input rates; other segments are a
  share of segment revenue; the net effect of revenue deferral, which reconciles management's segment figures to
  GAAP, is assumed to be zero from 2022 (bookings equal revenue over a full year).
- **2021 is estimated from what was public on 14 January 2022.** Nine months come from the Q3 10-Q. The fourth
  quarter is sized to the company's own outlook of 2 November 2021 ($2,020m of revenue after deferring $763m), split
  by segment and by cost line in the proportions of the fourth quarter of 2020. Revenue therefore equals the
  outlook ($8,660m) exactly; diluted EPS comes out at $3.23 against the outlook's $3.27, a check on the cost estimate.
- **Costs as printed.** The eight cost lines of Activision's income statement are each forecast as the average of
  their 2020 and 2021E share of revenue (2019, a restructuring year, is left out).
- **Three statements.** Working capital stays at its 2020 year-end share of revenue, property and equipment rolls
  forward with capital expenditure and depreciation, interest follows opening debt and cash, and equity moves with
  net income, share-based compensation and dividends. The balance sheet balances in every year.
- **One definition, two outputs.** Each row is written once as a formula template. Python evaluates it, and the
  same template is written to Excel as live formulas (reported figures in blue with the filing and page in a cell
  comment, assumptions on yellow). `--check` writes the workbook without stored results, recalculates it in
  LibreOffice and compares every formula cell with Python.
- **Every reported figure is checked against its source.** A test finds each of the 121 annual figures on the
  page of the 2020 10-K it cites (a 122nd, a zero, is printed as a dash).

The segment growth rates are the main judgement. They are on the workbook's Model sheet with the reasoning for
each on the Inputs sheet; step 3 compares the result with the management forecasts in the merger proxy.

## Step 3: the valuation

```
$ python -m cvm value
WACC 6.57%: cost of equity 6.92% (risk-free 1.51% + beta 1.275 x premium 4.24%), cost of debt 2.18% pre-tax (AAA, coverage 28x), equity weight 93.4%
unlevered free cash flow: 2022 2,643, 2023 2,887, 2024 2,984, 2025 3,070, 2026 3,159
DCF at 2.50% growth: enterprise value 69,991, net cash 7,654, equity 77,645 -> $98.91 per share (terminal value 83% of EV, 18.7x 2026E adjusted EBITDA)
market price $65.39 implies a 9.01% discount rate; deal price $95.00 implies 6.76%
EV / adjusted EBITDA 2022E: 12.3x unaffected, 18.8x at the deal price (adjusted EBITDA 2022E 3,560; management 3,552)
Allen & Company's 13.5x-18.0x peer range on this EBITDA: $70.98-$91.39
value per share, WACC (rows) x growth (columns):
           2.00%   2.25%   2.50%   2.75%   3.00%
   6.00%  102.17  107.48  113.56  120.56  128.73
   6.50%   91.85   95.94  100.54  105.75  111.71
   7.00%   83.59   86.82   90.41   94.43   98.94
   7.50%   76.84   79.45   82.32   85.49   89.01
   8.00%   71.21   73.35   75.69   78.25   81.07
method check: management cash flows through this DCF with Allen & Company's ranges give $83.82-$123.63; Allen & Company reported $84.73-$123.87
```

- **Cost of capital from January 2022 data only.** Damodaran's Software (Entertainment) unlevered beta (1.21,
  corrected for cash), his implied equity risk premium (4.24%) and Treasury rate (1.51%) at the start of 2022, and a
  synthetic rating from interest coverage priced with his January 2022 spreads. Tests read each figure from the
  pinned files.
- **DCF.** Unlevered free cash flow from the step-2 forecast, with share-based compensation treated as a cost (as
  Allen & Company did), discounted to 31 December 2021, Gordon growth after 2026. The implied exit multiple
  (18.7x adjusted EBITDA) is reported next to it as a check on the terminal value.
- **The method reproduces the banker's.** Feeding management's January 2022 cash flows through the same DCF, with
  Allen & Company's discount and growth ranges and Activision's public net cash, gives $83.82-$123.63 against the
  $84.73-$123.87 in the merger proxy. The forecast, not the arithmetic, is what differs.
- **Forecast against management.** Adjusted EBITDA 2022E is $3,560m here and $3,552m in management's forecasts.
  The two part in 2023, when management expects revenue to jump 23% to $10.6bn on new releases; this forecast has
  $9.6bn. Management's cash flows are higher from 2023, so its DCF range starts higher.
- **What the prices imply.** At $65.39 the market was discounting this forecast at 9.0%; the $95.00 offer
  corresponds to 6.8%, close to the 6.6% WACC. The market valued Activision at 12.3x 2022E adjusted EBITDA; the
  offer valued it at 18.8x, just above Allen & Company's 13.5x-18.0x peer range.
- **Multiples, and a limitation.** Peer multiples need consensus EBITDA estimates, which are not public, and
  Electronic Arts' share-price history is no longer published after its take-private. Instead of a partial peer
  set, the model shows Activision's own multiples at both prices and applies Allen & Company's disclosed peer
  ranges to this forecast.
- **The proxy is used only to check.** It is dated 21 March 2022, after the valuation date; nothing in the
  valuation reads from it.

The Valuation sheet of the workbook holds all of this as live formulas linked to the Model sheet, including the
sensitivity grid; the LibreOffice check in CI now compares 539 cells.

## Quick start

```bash
pip install -r requirements.txt
python scripts/fetch_filings.py          # downloads the 9 filings and checks their SHA-256
python -m cvm panel
python -m cvm show ATVI --as-of 2022-01-14
python -m cvm model --check            # forecast, Excel workbook, recalculation check
python -m cvm value                    # WACC, DCF, multiples, sensitivities, proxy benchmark
pytest -q
```

## Data

The filings are SEC 10-Ks as distributed by [FinanceBench](https://github.com/patronus-ai/financebench), pinned by
SHA-256 in `cvm/data/sources.py` with their filing dates. Deal terms are from Microsoft's announcement of
18 January 2022, Activision's merger proxy, and Microsoft's FY2024 10-K.

## License

MIT for the code. The filings are public SEC documents.
