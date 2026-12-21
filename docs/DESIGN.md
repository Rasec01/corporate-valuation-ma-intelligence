# Design note: Corporate Valuation & M&A Intelligence

## What it is for

A valuation and transaction-analysis workflow whose numbers can be checked: every historical figure is cited to the
filing it came from, the Excel model is driven by live formulas, and each method is tested against an outside
benchmark rather than only against itself.

The audience is a deals team, a transaction-advisory group, a corporate-development team or a private-equity
associate who wants to see that the analyst can build a model, defend its assumptions and say where it is wrong.

## The case study: Microsoft's acquisition of Activision Blizzard

| | |
|---|---|
| Announced | 18 January 2022: $95.00 per share in cash, $68.7bn including Activision's net cash |
| Premium | 45.3% to the closing price on 14 January 2022, the last trading day before the announcement (merger proxy) |
| Completed | 13 October 2023, total purchase price $75.4bn; goodwill $51.0bn, intangible assets $22.0bn (Microsoft FY2024 10-K, Note 7) |
| Filings available here | Activision 10-Ks for 2019–2022 and Microsoft 10-Ks for FY2019–FY2023 (FinanceBench copies of the SEC filings) |

It is the only pair among the filings available offline where both the acquirer and the target filed before the
deal, and it suits every module: a standalone valuation of the target, an all-cash deal financed from the
acquirer's balance sheet, a large premium to justify, and an outcome that has since been reported.

The questions the case study answers:

1. What was Activision worth on its own on 14 January 2022, using only what was public that day?
2. Did that support a $95 offer? What synergies does the premium imply?
3. What did the model say the deal would do to Microsoft's earnings per share, and what happened?

### No look-ahead

Each filing carries its filing date (read from its signature page), and the data layer can return the panel as it
stood on any date. Activision filed its 2021 10-K on 25 February 2022, after the announcement, so the valuation as of
14 January 2022 uses the 2020 10-K (filed 23 February 2021) and the 2021 quarterly reports. The 2021 annual figures
are used afterwards, to see how the forecast for that year held up.

| Filing | Filed |
|---|---|
| Activision 2019 / 2020 / 2021 / 2022 10-K | 27 Feb 2020 / 23 Feb 2021 / **25 Feb 2022** / 23 Feb 2023 |
| Microsoft FY2019 … FY2023 10-K | 1 Aug 2019, 30 Jul 2020, 29 Jul 2021, 28 Jul 2022, 27 Jul 2023 |

## Modules, in build order

| Step | Module | Output | Checked against |
|---|---|---|---|
| 1 | Cited historical data | Panel of statement values per company and fiscal year, every value cited to its page and line; restated values flagged; the panel as of any date | Accounting identities; the same year reported in two or three successive 10-Ks; SEC XBRL company facts where reachable |
| 2 | Three-statement forecast | Income statement, balance sheet and cash flow driven by a small set of assumptions; written to Excel with live formulas | Balance sheet balances and cash ties in every forecast year; the 2021 forecast against the 2021 actuals |
| 3 | Valuation | DCF (WACC from Damodaran's industry betas and equity risk premium), trading comparables, labelled WACC × growth sensitivity | The fairness-opinion DCF and comparables ranges in Activision's merger proxy; the market price on 14 January 2022 |
| 4 | Transaction analysis | Purchase price, premium, financing (cash and foregone interest), purchase-price allocation estimate, accretion/dilution, synergies implied by the premium | Microsoft's reported purchase-price allocation and the Activision contribution it reported after closing |
| 5 | Memo | A short investment memorandum for the case | — |

Monte Carlo is limited to the inputs where a distribution can be justified (revenue growth and margin from the
historical record, WACC from the range of published estimates). APV is left out: the deal is financed with cash,
so it adds nothing here. A Streamlit front end comes last, if at all; the Excel model is the deliverable.

## Data and access

| Source | Used for | Access |
|---|---|---|
| Company 10-Ks (FinanceBench copies of the SEC filings) | Historical statements with citations | Downloaded and checksummed by `scripts/fetch_filings.py` |
| SEC EDGAR XBRL company facts | Cross-check of the extracted values; quarterly data for the as-of date | `data.sec.gov`; the SEC asks for a contact in the `User-Agent` header (`SEC_USER_AGENT`) |
| Damodaran datasets | Industry betas, equity risk premium, default spreads | `pages.stern.nyu.edu` |
| Market prices | Share prices and shares outstanding on the valuation date | Recorded with their source in a small dated file |

The build environment used for the first version cannot reach `data.sec.gov` or Damodaran's site, so those clients
are tested on fixtures in the published formats and run live on a normal machine or in CI.

## Reuse of the due-diligence project

Statement extraction, citations and identity checks come from
[ai-financial-due-diligence](https://github.com/Rasec01/ai-financial-due-diligence). Running it on these nine
filings for the first time found six extraction gaps (statement titles such as "INCOME STATEMENTS", negatives
printed as "(43,935 )", MD&A tables titled like statements, labels running over two lines and others). They were
fixed there, with regression tests, before this project relied on them; its own evaluation was unchanged.

## Layout

```
cvm/
  data/        sources.py (filings, EDGAR), panel.py (cited panel, restatements, as-of), store.py (DuckDB)
  model/       forecast and Excel writer                      (step 2)
  valuation/   wacc.py, dcf.py, comps.py                      (step 3)
  deal/        accretion.py, ppa.py                           (step 4)
scripts/       fetch_filings.py
docs/          DESIGN.md, the memo
tests/
```
