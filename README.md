# Corporate Valuation & M&A Intelligence

Valuation and transaction analysis in which every historical figure is cited to the filing it came from, the model
is written to Excel with live formulas, and each method is checked against an outside benchmark.

The worked case is **Microsoft's acquisition of Activision Blizzard**: announced on 18 January 2022 at $95.00 per
share in cash ($68.7bn including Activision's net cash), a 45.3% premium to the last close, and completed on
13 October 2023 for $75.4bn. The project values Activision as of 14 January 2022 using only what was public that
day, estimates what the deal would do to Microsoft's earnings, and compares both with what happened.
The plan is in [`docs/DESIGN.md`](docs/DESIGN.md); the conclusion is in the
**[investment memorandum](docs/MEMO.md)**.

## Status

| Step | Module | State |
|---|---|---|
| 1 | Cited historical data: panel, restatements, as-of views, DuckDB store, SEC XBRL cross-check, Q3 2021 interim figures | **done** |
| 2 | Three-statement forecast by segment, Excel model with live formulas | **done** |
| 3 | WACC, DCF, multiples, sensitivity; benchmarked against the merger-proxy fairness analysis | **done** |
| 4 | Premium, financing, accretion/dilution, purchase-price allocation; checked against Microsoft's reported figures | **done** |
| 5 | Investment memorandum, generated from the model: [`docs/MEMO.md`](docs/MEMO.md) | **done** |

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
recalculated in LibreOffice: 547 formula cells, largest relative difference from Python 1.1e-11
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
sensitivity grid.

## Step 4: the deal from Microsoft's side

```
$ python -m cvm deal
premium 45.3% to the unaffected price ($23.2bn); equity value $74.6bn, enterprise value $66.9bn; the offer is 4.0% below the DCF value of $98.91
financing: all cash, 57% of Microsoft's $130bn of cash and short-term investments (June 2021), after-tax cost 1.29%
Microsoft FY2023 diluted EPS with Activision from 1 July 2022 (standalone $9.68):
  announcement assumptions                     $9.71  +0.3%
    same, without forgone interest             $9.84  +1.6%
  actual allocation (Note 8)                   $9.48  -2.1%
    same, without forgone interest             $9.71  +0.3%
    same, Activision's actual 2022 earnings    $9.55  -1.3%
  Microsoft's reported pro forma               $9.55  -1.3%
first-year amortization of acquired intangibles: $1,864m assumed, $3,072m actual (technology intangibles written off over 4 years)
Microsoft's pro forma implies Activision earned $1,507m; it reported $1,513m for 2022; this forecast had $2,643m
goodwill: $48.1bn estimated, $51.0bn reported; intangibles 25% of price assumed, 29% reported
2022 revenue: forecast 8,956, reported 7,528 (+19%)
2022 operating income: forecast 3,105, reported 1,670 (+86%)
2022 net income: forecast 2,541, reported 1,513 (+68%)
```

- **Premium and price.** $95.00 is a 45.3% premium to the unaffected close ($23.2bn), an equity value of $74.6bn
  and 18.8x 2022E adjusted EBITDA, and 4% below this model's DCF value, so at a 6.6% WACC the price needs no
  synergies to pay off; at the market's implied 9.0% it needs $23.2bn of them.
- **Financing.** All cash: 57% of the $130bn of cash and short-term investments Microsoft reported in June 2021,
  at an after-tax cost of 1.3% (its FY2021 interest yield).
- **Accretion or dilution, on Microsoft's reported FY2023.** Microsoft's own FY2023 (to June 2023) is the standalone
  base, and Activision is added from 1 July 2022, the basis of Microsoft's pro forma in Note 8. With the
  announcement-day assumptions (a quarter of the price in intangibles amortized over ten years) the deal is
  neutral (+0.3%). The reported allocation front-loads amortization: $9.7bn of technology intangibles over four
  years make the first-year charge $3.1bn, not $1.9bn.
- **The method reproduces Microsoft's number.** With Activision's reported 2022 earnings in place of the forecast,
  the pro forma rebuilt from Note 8 gives $9.55, exactly the figure Microsoft reported (-1.3%). Working backwards,
  Microsoft's pro forma implies Activision earned $1,507m; Activision reported $1,513m for 2022.
- **What the forecast got wrong.** The whole gap is the Activision forecast: 2022 revenue $8,956m against $7,528m
  reported, net income $2,541m against $1,513m. Management's December 2021 forecasts in the merger proxy were
  already cut for "the underperformance of the recently launched version of Call of Duty"; the public outlook of
  November 2021 that this forecast is built on was not. The forecast is kept as it was, with this reported next to
  it, rather than re-fitted after the fact.
- **Goodwill.** Estimated at $48.1bn from the forecast balance sheet and the assumed intangibles, against $51.0bn
  reported; intangibles came to 29% of the price, not the assumed 25%.

The Deal sheet of the workbook carries all of this as formulas linked to the Model and Valuation sheets, with every
Microsoft figure in blue and its 10-K page in a cell comment; tests find each figure on its page.

## Step 5: the memorandum

[`docs/MEMO.md`](docs/MEMO.md) is a two-page investment memorandum as of 14 January 2022: the recommendation (accept
$95.00), the offer, the standalone value with its sensitivity, the market view, the deal for Microsoft and the risks,
with a postscript against what was later reported. It is written by `python -m cvm memo` from the model, and a test
fails if the committed memo differs from what the model produces, so its figures cannot drift from the numbers.

## Quick start

```bash
pip install -r requirements.txt
python scripts/fetch_filings.py          # downloads the 9 filings and checks their SHA-256
python -m cvm panel
python -m cvm show ATVI --as-of 2022-01-14
python -m cvm model --check            # forecast, Excel workbook, recalculation check
python -m cvm value                    # WACC, DCF, multiples, sensitivities, proxy benchmark
python -m cvm deal                     # premium, financing, accretion/dilution, purchase-price allocation
python -m cvm memo                     # rewrites docs/MEMO.md from the model
pytest -q
```

## Data

The filings are SEC 10-Ks as distributed by [FinanceBench](https://github.com/patronus-ai/financebench), pinned by
SHA-256 in `cvm/data/sources.py` with their filing dates. Deal terms are from Microsoft's announcement of
18 January 2022, Activision's merger proxy, and Microsoft's FY2024 10-K.

## License

MIT for the code. The filings are public SEC documents.
