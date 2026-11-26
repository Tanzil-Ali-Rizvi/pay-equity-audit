"""Governed tools for the pay-equity assistant. Each returns a small JSON-safe dict of rounded facts from metrics.py.

The assistant may only quote numbers that appear in these results (see agent.check_grounding).
"""
from __future__ import annotations

import re
from functools import lru_cache

import pandas as pd

from . import data as d
from . import metrics as m

Y = d.LATEST
DEPT_ALIASES = {
    "police": "POL", "mcpd": "POL", "fire": "FRS", "fire and rescue": "FRS", "health": "HHS", "hhs": "HHS", "human services": "HHS",
    "transportation": "DOT", "transit": "DOT", "ride on": "DOT", "corrections": "COR", "correction": "COR", "jail": "COR",
    "alcohol": "ABS", "liquor": "ABS", "general services": "DGS", "libraries": "LIB", "library": "LIB", "permitting": "DPS",
    "technology": "TBS", "it department": "TBS", "environmental": "DEP", "environment": "DEP", "recreation": "REC", "rec": "REC",
    "sheriff": "SHF", "housing": "HCA", "county council": "CCL", "council": "CCL", "finance": "FIN", "county attorney": "CAT",
    "human resources": "OHR", "hr": "OHR", "animal services": "OAS", "animal": "OAS", "county executive": "CEX",
    "management and budget": "OMB", "budget office": "OMB", "procurement": "PRO", "elections": "BOE", "inspector general": "OIG",
    "emergency management": "DHS", "public information": "PIO", "consumer protection": "OCP", "legislative oversight": "OLO",
    "agriculture": "OAG", "labor relations": "OLR", "human rights": "HRC", "racial equity": "ORE", "grants": "OGM",
    "zoning": "ZAH", "food systems": "OFR", "intergovernmental": "IGR", "board of appeals": "BOA", "merit system": "MPB",
    "ethics": "ECM", "community engagement": "CEC", "community use": "CUS",
}
DEPT_METRICS = {
    "raw_gap": ["raw gap", "pay gap", "gender gap", "gap"], "adjusted_gap": ["adjusted gap", "unexplained", "like-for-like"],
    "women_share": ["women", "female", "share of women", "women share", "most women"], "remediation_cost": ["cost", "costs", "expensive", "money", "budget"],
    "below_min": ["below minimum", "below the minimum", "under the minimum", "below range"], "employees": ["largest", "biggest", "headcount", "employees", "staff"],
}
LABELS = {"raw_gap": "Raw median gap, full-time (%)", "adjusted_gap": "Adjusted gap (%)", "women_share": "Women share (%)",
          "remediation_cost": "Adjustment cost ($)", "below_min": "Full-time employees below range minimum", "employees": "Employees"}


def _r(x, n=1):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    v = round(float(x), n)
    return int(v) if v == int(v) and (abs(v) >= 10 or n == 0) else v


@lru_cache
def _deps() -> pd.DataFrame:
    return m.departments(Y)


@lru_cache
def _groups() -> pd.DataFrame:
    return m.comparator_groups(Y)


@lru_cache
def _rem() -> pd.DataFrame:
    return m.remediation(Y)


@lru_cache
def _head() -> dict:
    return m.headline(Y)


def resolve_department(text: str) -> str | None:
    t = text.lower()
    codes = set(_deps().department)
    for mm in re.finditer(r"\b([A-Z]{3})\b", text):
        if mm.group(1) in codes:
            return mm.group(1)
    for alias, code in sorted(DEPT_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(alias)}\b", t):
            return code
    for r in _deps().itertuples():
        core = re.sub(r"^(department of|office of( the)?|offices of the) ", "", r.department_name.lower())
        if core in t:
            return r.department
    return None


def resolve_group(text: str) -> str | None:
    dept = resolve_department(text)
    if not dept:
        return None
    mm = re.search(r"\b(?:grade|band|level)\s*([A-Z]{0,2}\d{1,2})\b|\b([A-Z]{1,2}\d{1,2}|\d{1,2})\b(?!\s*%)", text.replace(dept, " "), re.I)
    if not mm:
        return None
    grade = (mm.group(1) or mm.group(2)).upper()
    key = f"{dept} | {grade}"
    return key if key in set(_groups().comparator) else None


def resolve_metric(text: str) -> str | None:
    t = text.lower()
    best, length = None, 0
    for k, words in DEPT_METRICS.items():
        for w in words:
            if re.search(rf"\b{re.escape(w)}\b", t) and len(w) > length:
                best, length = k, len(w)
    return best


# ------------------------------------------------------------------ tools
def overview() -> dict:
    h = _head()
    return {"employer": "Montgomery County, Maryland (public employer)", "year": Y, "employees": h["employees"], "women_share": _r(h["women_share"]),
            "part_time": h["part_time"], "part_time_women_share": _r(h["part_time_women_share"]), "full_time": h["full_time"],
            "raw_gap_all": _r(h["raw_gap_all"]), "raw_gap_full_time": _r(h["raw_gap_ft"]),
            "median_men_full_time": _r(h["median_men_ft"], 0), "median_women_full_time": _r(h["median_women_ft"], 0),
            "adjusted_gap": _r(h["adjusted_gap"], 2), "adjusted_ci": [_r(h["adjusted_ci_low"], 2), _r(h["adjusted_ci_high"], 2)],
            "adjusted_p": _r(h["adjusted_p"], 3), "total_pay_gap_full_time": _r(h["total_pay_gap_ft"]),
            "groups_tested": h["groups_tested"], "groups_flagged": h["groups_flagged"], "groups_adjust": h["groups_adjust"],
            "groups_justify": h["groups_justify"], "groups_explained": h["groups_explained"], "below_min": h["below_min"],
            "remediation_cost": _r(h["remediation_cost"], 0), "remediation_people": h["remediation_people_unique"],
            "remediation_pct_payroll": _r(h["remediation_pct_payroll"], 2), "threshold": _r(d.EU_THRESHOLD, 0),
            "source": "Montgomery County open data (employee salaries 2025) and FY26 salary schedules"}


def department_profile(department: str) -> dict:
    code = resolve_department(department) or department.upper()
    dp = _deps().set_index("department")
    if code not in dp.index:
        return {"error": f"no department matching '{department}'"}
    r = dp.loc[code]
    g = _groups()[_groups().department == code]
    flagged = g[g.action != "None"]
    return {"department": r.department_name, "code": code, "status": r.status, "employees": int(r.employees), "full_time": int(r.full_time),
            "women_share": _r(r.women_share), "raw_gap": _r(r.raw_gap), "adjusted_gap": _r(r.adjusted_gap, 2), "adjusted_p": _r(r.adjusted_p, 3),
            "groups_tested": int(r.groups_tested), "groups_flagged": int(r.groups_flagged), "groups_adjust": int(r.groups_adjust), "below_min": int(r.below_min),
            "remediation_cost": _r(r.remediation_cost, 0),
            "flagged_groups": [{"group": x.comparator, "gap": _r(x.gap), "unexplained_gap": _r(x.unexplained_gap), "action": x.action}
                               for x in flagged.itertuples()]}


def group_detail(group: str) -> dict:
    key = resolve_group(group) or group
    g = _groups().set_index("comparator")
    if key not in g.index:
        return {"error": f"no comparator group '{group}' with 3+ women and 3+ men"}
    r = g.loc[key]
    rq = _rem()
    cost = rq.loc[(rq.comparator == key) & (rq.kind == "Pay-gap group"), "cost"].sum()
    people = rq.loc[(rq.comparator == key) & (rq.kind == "Pay-gap group"), "people"].sum()
    return {"group": key, "department": r.department_name, "grade": r.grade, "pay_family": r.family, "women": int(r.women), "men": int(r.men),
            "median_women": _r(r.median_women, 0), "median_men": _r(r.median_men, 0), "raw_gap": _r(r.gap), "p_value": _r(r.p_value, 3),
            "long_service_women_pct": _r(r.long_service_women), "long_service_men_pct": _r(r.long_service_men),
            "unexplained_gap": _r(r.unexplained_gap), "unexplained_p": _r(r.unexplained_p, 3), "women_at_min": int(r.women_at_min),
            "men_at_min": int(r.men_at_min), "action": r.action, "cost": _r(cost, 0), "women_lifted": int(people), "threshold": _r(d.EU_THRESHOLD, 0)}


def review_queue(action: str = "Adjust") -> dict:
    rq = _rem()
    kinds = {"below": "Below range minimum"}
    if action.lower().startswith("below"):
        sel = rq[rq.kind == kinds["below"]]
    elif action.lower() == "all":
        sel = rq
    else:
        sel = rq[(rq.kind == "Pay-gap group") & (rq.action.str.lower() == action.lower())]
    sel = sel.sort_values("cost", ascending=False)
    return {"action": action, "items": int(len(sel)), "cost": _r(sel.cost.sum(), 0), "people": int(sel.people.sum()),
            "list": [{"id": x.id, "group": x.comparator, "department": x.department_name, "kind": x.kind, "action": x.action,
                      "gap": _r(x.gap), "unexplained_gap": _r(x.unexplained_gap), "p_value": _r(x.p_value, 3), "people": int(x.people),
                      "cost": _r(x.cost, 0)} for x in sel.head(12).itertuples()]}


def remediation_budget(budget: float | None = None) -> dict:
    h = _head()
    out = {"gap_cost": _r(h["remediation_gap_cost"], 0), "min_cost": _r(h["remediation_min_cost"], 0), "total_cost": _r(h["remediation_cost"], 0),
           "people": h["remediation_people_unique"], "pct_payroll": _r(h["remediation_pct_payroll"], 2), "groups_adjust": h["groups_adjust"],
           "below_min": h["below_min"], "base_payroll_m": _r(h["payroll_base"] / 1e6, 0)}
    if budget:
        out |= {"budget": _r(budget, 0), "fits": bool(budget >= h["remediation_cost"]), "headroom": _r(budget - h["remediation_cost"], 0)}
    return out


def gap_drivers() -> dict:
    dec = m.decomposition(Y)
    ot = m.overtime(Y)
    h = _head()
    return {"steps": [{"step": r.step, "gap": _r(r.gap, 2), "p_value": _r(r.p_value, 3)} for r in dec.itertuples()],
            "base_gap_full_time": _r(ot["base_gap_ft"]), "total_pay_gap_full_time": _r(ot["total_gap_ft"]),
            "overtime_share_men": _r(h["overtime_share_men"]), "overtime_share_women": _r(h["overtime_share_women"]),
            "median_overtime_men": _r(ot["median_ot_men"], 0), "median_overtime_women": _r(ot["median_ot_women"], 0),
            "overtime_total_m": _r(ot["total"] / 1e6), "overtime_top10_share": _r(ot["top10_share"]),
            "overtime_departments": [{"department": x["department"], "share": _r(x["share"])} for x in ot["top_departments"][:4]]}


def pay_ranges() -> dict:
    rs = m.range_summary(Y)
    cg = m.compa_by_gender_within_grade(Y)
    h = _head()
    return {"median_compa_ratio": _r(h["median_compa_ratio"], 2), "below_min": h["below_min"], "above_max": h["above_max"], "at_max": h["at_max"],
            "with_range": h["with_range"], "grades_compared": cg["grades"], "grades_women_lower": cg["women_lower"],
            "grades_women_higher": cg["women_higher"], "p_value": _r(cg["p_value"], 3),
            "families": [{"family": r.family, "employees": int(r.employees), "compa_men": _r(r.compa_men, 2), "compa_women": _r(r.compa_women, 2),
                          "below_min": int(r.below_min), "at_max_share": _r(r.at_max_share)} for r in rs.itertuples()]}


def trend() -> dict:
    t = m.trends()
    rows = [{"year": int(r.year), "raw_gap_all": _r(r.raw_gap_all, 2), "adjusted_gap": _r(r.adjusted_gap, 2), "total_pay_gap_full_time": _r(r.total_pay_gap_ft, 2),
             "women_share": _r(r.women_share)} for r in t.itertuples()]
    peak = t.loc[t.adjusted_gap.idxmax()]
    return {"series": rows, "first": rows[0], "latest": rows[-1], "adjusted_peak_year": int(peak.year), "adjusted_peak": _r(peak.adjusted_gap, 2)}


def uk_benchmark(company: str | None = None) -> dict:
    s = m.uk_summary()
    us = m.uk_us_parents()
    first, last = s.iloc[0], s.iloc[-1]
    out = {"employers_latest": int(last.employers), "reporting_year": last.reporting_year, "median_gap_first": _r(first.median_of_median_gaps),
           "median_gap_latest": _r(last.median_of_median_gaps), "share_gap_5plus": _r(last.share_gap_5plus), "us_parents": int(len(us)),
           "us_median_gap": _r(us.median_gap.median()), "us_share_gap_5plus": _r((us.median_gap >= d.EU_THRESHOLD).mean() * 100, 0),
           "quartile_gap_points": _r(m.uk_quartile_gap(), 0),
           "top_us": [{"company": r.us_parent, "uk_entity": r.employer, "median_gap": _r(r.median_gap)} for r in us.head(5).itertuples()],
           "sectors": [{"sector": r.sector, "median_gap": _r(r.median_gap)} for r in m.uk_sectors().head(3).itertuples()]}
    if company:
        hit = us[us.us_parent.str.lower().str.contains(re.escape(company.lower()))]
        if len(hit):
            r = hit.iloc[0]
            out["company"] = {"company": r.us_parent, "uk_entity": r.employer, "median_gap": _r(r.median_gap), "mean_gap": _r(r.mean_gap),
                              "bonus_gap": _r(r.median_bonus_gap), "female_top_q": _r(r.female_top_q), "female_lower_q": _r(r.female_lower_q),
                              "first_year": int(r.first_year), "first_median_gap": _r(r.first_median_gap),
                              "rank": int(hit.index[0]) + 1, "of": int(len(us))}
        else:
            out["company_error"] = f"no UK filing matched to a US parent named '{company}'"
    return out


def rank_departments(metric: str = "raw_gap", order: str = "highest", n: int = 5) -> dict:
    dp = _deps()
    dp = dp[dp.full_time >= 40]
    if metric not in LABELS:
        return {"error": f"unknown metric '{metric}'"}
    high = order != "lowest"
    s = dp.sort_values(metric, ascending=not high).head(n)
    nd = 0 if metric in ("remediation_cost", "below_min", "employees") else 1
    return {"metric": LABELS[metric], "metric_key": metric, "order": order, "scope": "departments with 40+ full-time staff",
            "count": int(len(dp)), "departments": [{"department": r.department_name, "value": _r(getattr(r, metric), nd)} for r in s.itertuples()]}


TOOLS = {"overview": overview, "department_profile": department_profile, "group_detail": group_detail, "review_queue": review_queue,
         "remediation_budget": remediation_budget, "gap_drivers": gap_drivers, "pay_ranges": pay_ranges, "trend": trend,
         "uk_benchmark": uk_benchmark, "rank_departments": rank_departments}


def _spec(name: str, desc: str, props: dict | None = None, req: list | None = None) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc,
                                             "parameters": {"type": "object", "properties": props or {}, "required": req or []}}}


TOOL_SPECS = [
    _spec("overview", "Headline pay-equity results for the whole employer: raw, adjusted and total-pay gaps, groups flagged, cost to fix."),
    _spec("department_profile", "One department: status, gaps, flagged groups, below-minimum count and cost.",
          {"department": {"type": "string"}}, ["department"]),
    _spec("group_detail", "One comparator group (same department and grade), e.g. 'POL | 15': medians, gap, unexplained gap, action, cost.",
          {"group": {"type": "string"}}, ["group"]),
    _spec("review_queue", "Items needing a decision: Adjust, Justify, Explained groups, 'Below minimum', or 'all'.",
          {"action": {"type": "string", "enum": ["Adjust", "Justify", "Explained", "Below minimum", "all"]}}),
    _spec("remediation_budget", "Cost of fixing pay gaps and below-minimum pay; optional budget to test.", {"budget": {"type": "number"}}),
    _spec("gap_drivers", "What explains the gap: step-by-step regression and the overtime effect on total pay."),
    _spec("pay_ranges", "Pay against published ranges: compa-ratios, below minimum, at/above maximum, by pay family."),
    _spec("trend", "Raw, adjusted and total-pay gaps by year, 2019-2025."),
    _spec("uk_benchmark", "UK gender pay gap filings: market benchmark and UK arms of US companies.", {"company": {"type": "string"}}),
    _spec("rank_departments", "Rank departments by raw_gap, adjusted_gap, women_share, remediation_cost, below_min or employees.",
          {"metric": {"type": "string", "enum": list(LABELS)}, "order": {"type": "string", "enum": ["highest", "lowest"]}}, ["metric"]),
]
