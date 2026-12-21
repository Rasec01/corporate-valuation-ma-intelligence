"""
The cited historical panel.

Each 10-K reports two or three fiscal years, so most company-years appear in more than one filing. The panel keeps
every observation, with the filing it came from, its filing date and its citation (page, line, the printed text),
and derives three views from them:

- latest:       for each company, concept and fiscal year, the value from the most recent filing (as restated)
- as_of(date):  the same, using only filings published on or before the date (no look-ahead)
- restatements: company-years whose value differs between filings, with every version and its source

Values are extracted by ai-financial-due-diligence, which also runs the accounting identity checks on every statement.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date

from .sources import Filing, fetch_filing

# Amounts printed in millions are identical across filings unless restated, so they are compared exactly (to a
# relative 1e-9 for floating point). Per-share figures can be rounded differently, so half a cent is allowed.
PER_SHARE_TOL = 0.005


@dataclass(frozen=True)
class Observation:
    ticker: str
    concept: str
    fiscal_year: int
    value: float            # in currency units (scale applied), per-share values as printed
    doc_id: str
    filed: date
    page: int
    line_id: str
    quote: str              # the printed cell, e.g. "(1,749)"
    label: str              # the row label as printed

    def as_dict(self) -> dict:
        d = asdict(self)
        d["filed"] = self.filed.isoformat()
        return d


@dataclass(frozen=True)
class CheckRecord:
    ticker: str
    doc_id: str
    name: str
    period: str
    status: str
    difference: float | None


def extract(f: Filing) -> tuple[list[Observation], list[CheckRecord]]:
    """All statement values in one filing, with citations, and the identity checks run on them."""
    from fdd.pipeline import analyse, load_document

    a = analyse(load_document(fetch_filing(f)))
    obs = []
    for (concept, period), v in a.index.items():
        if not str(period).isdigit():
            continue                      # a column whose year could not be read is left out, not guessed
        c = v.citation
        obs.append(Observation(f.ticker, concept, int(period), float(v.value), f.doc_id, f.filed, c.page, c.line_id,
                               c.quote, v.label))
    checks = [CheckRecord(f.ticker, f.doc_id, c.name, str(c.period), c.status.value, c.difference) for c in a.checks]
    return obs, checks


def build(filings: list[Filing]) -> tuple[list[Observation], list[CheckRecord]]:
    obs, checks = [], []
    for f in sorted(filings, key=lambda x: x.filed):
        o, c = extract(f)
        obs += o
        checks += c
    return obs, checks


def _key(o: Observation):
    return (o.ticker, o.concept, o.fiscal_year)


def as_of(obs: list[Observation], when: date | None = None) -> dict[tuple, Observation]:
    """The latest value of every company-year among filings published on or before `when` (all filings if None)."""
    out: dict[tuple, Observation] = {}
    for o in sorted(obs, key=lambda x: x.filed):
        if when is None or o.filed <= when:
            out[_key(o)] = o
    return out


def latest(obs: list[Observation]) -> dict[tuple, Observation]:
    return as_of(obs, None)


def _differs(a: float, b: float, concept: str = "") -> bool:
    if concept.startswith("eps"):
        return abs(a - b) > PER_SHARE_TOL
    return abs(a - b) > 1e-9 * max(abs(a), abs(b), 1.0)


def restatements(obs: list[Observation]) -> list[dict]:
    """Company-years reported differently in different filings, oldest version first."""
    groups: dict[tuple, list[Observation]] = defaultdict(list)
    for o in obs:
        groups[_key(o)].append(o)
    out = []
    for k, os_ in groups.items():
        os_ = sorted(os_, key=lambda x: x.filed)
        if any(_differs(os_[0].value, o.value, k[1]) for o in os_[1:]):
            out.append({"ticker": k[0], "concept": k[1], "fiscal_year": k[2],
                        "versions": [(o.doc_id, o.value, o.page, o.quote) for o in os_]})
    return sorted(out, key=lambda r: (r["ticker"], r["fiscal_year"], r["concept"]))


def consistency(obs: list[Observation]) -> dict:
    """How often a company-year reported in two or more filings has the same value in each."""
    groups: dict[tuple, list[float]] = defaultdict(list)
    for o in obs:
        groups[_key(o)].append(o.value)
    multi = {k: v for k, v in groups.items() if len(v) > 1}
    same = sum(1 for k, v in multi.items() if not any(_differs(v[0], x, k[1]) for x in v[1:]))
    return {"company_years": len(groups), "reported_more_than_once": len(multi), "identical": same,
            "differ": len(multi) - same}
