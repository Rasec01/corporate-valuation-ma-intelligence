"""Activision Blizzard history used by the forecast, every figure with its source.

Annual figures are from the 2020 10-K (filed 23 February 2021): statements of operations (page 61), balance sheet
(page 60), cash flows (page 64) and segment note (pages 88-89). Page numbers are PDF pages of the FinanceBench file,
and tests/test_model.py checks that each figure is printed on its page. Interim figures are from the Q3 2021 10-Q
(filed 2 November 2021) and the company's outlook in its Q3 2021 earnings release (8-K, filed the same day): the
latest public information before 14 January 2022. Amounts in $ millions.
"""
DOC = "ACTIVISIONBLIZZARD_2020_10K"
Q3_10Q = "10-Q for Q3 2021, accession 0001628280-21-021200, filed 2021-11-02"
Q3_8K = "Q3 2021 earnings release (8-K exhibit 99.1), accession 0001104659-21-133016, filed 2021-11-02"

# name: ({year: value}, page)
ANNUAL = {
    # statements of operations, page 61
    "revenue":       ({2018: 7500, 2019: 6489, 2020: 8086}, 61),
    "c_product":     ({2018: 719, 2019: 656, 2020: 705}, 61),
    "c_sra_product": ({2018: 371, 2019: 240, 2020: 269}, 61),
    "c_gameops":     ({2018: 1028, 2019: 965, 2020: 1131}, 61),
    "c_sra_ingame":  ({2018: 399, 2019: 233, 2020: 155}, 61),
    "c_pd":          ({2018: 1101, 2019: 998, 2020: 1150}, 61),
    "c_sm":          ({2018: 1062, 2019: 926, 2020: 1064}, 61),
    "c_ga":          ({2018: 822, 2019: 732, 2020: 784}, 61),
    "c_restr":       ({2018: 10, 2019: 132, 2020: 94}, 61),
    "total_costs":   ({2018: 5512, 2019: 4882, 2020: 5352}, 61),
    "ebit":          ({2018: 1988, 2019: 1607, 2020: 2734}, 61),
    "interest":      ({2018: 71, 2019: -26, 2020: 87}, 61),
    "loss_debt":     ({2018: 40, 2019: 0, 2020: 31}, 61),
    "pretax":        ({2018: 1877, 2019: 1633, 2020: 2616}, 61),
    "tax":           ({2018: 29, 2019: 130, 2020: 419}, 61),
    "net_income":    ({2018: 1848, 2019: 1503, 2020: 2197}, 61),
    "shares_dil":    ({2018: 771, 2019: 771, 2020: 778}, 61),
    "eps":           ({2018: 2.40, 2019: 1.95, 2020: 2.82}, 61),
    # segment note and reconciliation, pages 88-89 (net revenues from external customers)
    "seg_act":       ({2018: 2458, 2019: 2219, 2020: 3942}, 88),
    "seg_bli":       ({2018: 2238, 2019: 1676, 2020: 1794}, 88),
    "seg_king":      ({2018: 2086, 2019: 2031, 2020: 2164}, 88),
    "nonrep":        ({2018: 480, 2019: 462, 2020: 519}, 89),
    "deferral":      ({2018: 238, 2019: 101, 2020: -333}, 89),
    "amort":         ({2018: 370, 2019: 203, 2020: 79}, 89),
    # cash flows, page 64
    "dep_amort":     ({2018: 509, 2019: 328, 2020: 197}, 64),
    "sbc":           ({2018: 209, 2019: 166, 2020: 218}, 64),
    "capex":         ({2018: 131, 2019: 116, 2020: 78}, 64),
    "dividends":     ({2018: 259, 2019: 283, 2020: 316}, 64),
    # balance sheet, page 60
    "cash":          ({2019: 5794, 2020: 8647}, 60),
    "ar":            ({2019: 848, 2020: 1052}, 60),
    "swdev_cur":     ({2019: 322, 2020: 352}, 60),
    "oca":           ({2019: 328, 2020: 514}, 60),
    "swdev_nc":      ({2019: 54, 2020: 160}, 60),
    "ppe":           ({2019: 253, 2020: 209}, 60),
    "dta":           ({2019: 1293, 2020: 1318}, 60),
    "other_assets":  ({2019: 658, 2020: 641}, 60),
    "intangibles":   ({2019: 531, 2020: 451}, 60),
    "goodwill":      ({2019: 9764, 2020: 9765}, 60),
    "total_assets":  ({2019: 19845, 2020: 23109}, 60),
    "ap":            ({2019: 292, 2020: 295}, 60),
    "defrev":        ({2019: 1375, 2020: 1689}, 60),
    "accrued":       ({2019: 1248, 2020: 1116}, 60),
    "ltd":           ({2019: 2675, 2020: 3605}, 60),
    "dtl":           ({2019: 505, 2020: 418}, 60),
    "other_liab":    ({2019: 945, 2020: 949}, 60),
    "total_liab":    ({2019: 7040, 2020: 8072}, 60),
    "equity":        ({2019: 12805, 2020: 15037}, 60),
}

# Nine months to 30 September, from the Q3 2021 10-Q (statements of operations, segment note and its
# reconciliation, cash flows). The 2020 column lets the fourth quarter of 2020 be derived as year minus nine months.
NINE_MONTHS = {
    #                 2021   2020
    "revenue":       (6640, 5674),
    "seg_act":       (2321, 2285),
    "seg_bli":       (1347, 1264),
    "seg_king":      (1896, 1587),
    "nonrep":        (303, 232),
    "deferral":      (773, 306),
    "c_product":     (375, 357),
    "c_sra_product": (272, 152),
    "c_gameops":     (925, 819),
    "c_sra_ingame":  (87, 115),
    "c_pd":          (1016, 802),
    "c_sm":          (727, 722),
    "c_ga":          (614, 529),
    "c_restr":       (46, 39),
    "ebit":          (2578, 2139),
    "interest":      (52, 55),
    "pretax":        (2526, 2053),
    "tax":           (391, 365),
    "net_income":    (2135, 1688),
    "shares_dil":    (784, 777),
    "dep_amort":     (88, 152),
    "amort":         (8, 62),
    "sbc":           (259, 138),
    "capex":         (59, 56),
}

# Company outlook for the quarter ending 31 December 2021 (8-K, 2 November 2021).
OUTLOOK_Q4 = {
    "revenue": 2020,             # GAAP net revenues
    "deferral_change": 763,      # change in deferred revenues: revenue deferred in Q4 (reconciliation sign: -763)
    "eps_fy": 3.27,              # GAAP diluted EPS outlook for the full year 2021
    "revenue_fy": 8660,
}
Q3_2021_AMORT = 2                # amortization of intangibles in the three months to 30 September 2021 (10-Q)
