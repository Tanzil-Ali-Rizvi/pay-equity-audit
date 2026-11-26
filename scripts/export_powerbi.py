"""Export the raw tables, Python-only statistics and reference values for the Power BI model (powerbi/data/)."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from payequity import data as d  # noqa: E402
from payequity import metrics as m  # noqa: E402

OUT = ROOT / "powerbi" / "data"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    p = d.payroll()
    e = p[p.year == d.LATEST]
    cols = ["employee_key", "department", "department_name", "division", "grade", "family", "gender", "base_salary", "overtime_pay", "longevity_pay"]
    emp = e[cols].copy()
    for c in ("base_salary", "overtime_pay", "longevity_pay"):
        emp[c] = emp[c].round(2)
    emp.to_csv(OUT / "employees.csv", index=False)

    r = d.ranges().copy()
    r["family"] = r["plan"].map(d.PLAN_FAMILY).fillna(r["plan"])
    r[["grade", "plan", "family", "minimum", "midpoint", "maximum", "range_type"]].to_csv(OUT / "ranges.csv", index=False)

    cg = m.comparator_groups(d.LATEST)
    cg[["comparator", "unexplained_gap", "unexplained_p"]].round(12).to_csv(OUT / "group_stats.csv", index=False)

    t = m.trends()
    t[["year", "employees", "women_share", "raw_gap_all", "raw_gap_ft", "adjusted_gap", "adjusted_ci_low", "adjusted_ci_high",
       "total_pay_gap_ft", "overtime_total"]].round(4).to_csv(OUT / "trend.csv", index=False)

    rows = [("Decomposition", f"{i + 1}. {x.step}", x.gap, x.p_value, f"n = {x.n:,}; R² {x.r2:.3f}", i + 1)
            for i, x in enumerate(m.decomposition(d.LATEST).itertuples())]
    h = m.headline(d.LATEST)
    rows.append(("Headline", "Adjusted gap, 95% CI low", h["adjusted_ci_low"], None, "OLS, HC1 robust SE", 10))
    rows.append(("Headline", "Adjusted gap, 95% CI high", h["adjusted_ci_high"], None, "OLS, HC1 robust SE", 11))
    cw = m.compa_by_gender_within_grade(d.LATEST)
    rows.append(("Ranges", "Grades where women's compa-ratio is lower", cw["women_lower"], cw["p_value"], f"of {cw['grades']} grades (sign test)", 12))
    pd.DataFrame(rows, columns=["group", "finding", "value", "p_value", "note", "order"]).round(6).to_csv(OUT / "findings.csv", index=False)

    us = m.uk_us_parents()
    keep = ["us_parent", "employer", "sector", "median_gap", "mean_gap", "median_bonus_gap", "female_top_q", "female_lower_q"]
    us[keep].to_csv(OUT / "uk_us_parents.csv", index=False)
    m.uk_summary()[["year", "reporting_year", "employers", "median_of_median_gaps", "share_gap_5plus", "us_median_of_median_gaps"]].to_csv(
        OUT / "uk_summary.csv", index=False)

    rq = m.remediation(d.LATEST)
    ref = [
        ("employees", "Employees, 2025", h["employees"]), ("women_pct", "Women (%)", h["women_share"]),
        ("part_time", "Likely part-time", h["part_time"]), ("full_time", "Full-time", h["full_time"]),
        ("raw_gap_all", "Raw median gap, all employees (%)", h["raw_gap_all"]), ("median_men_ft", "Median base, full-time men ($)", h["median_men_ft"]),
        ("median_women_ft", "Median base, full-time women ($)", h["median_women_ft"]), ("raw_gap_ft", "Raw median gap, full-time (%)", h["raw_gap_ft"]),
        ("total_gap_ft", "Total-pay median gap, full-time (%)", h["total_pay_gap_ft"]), ("ot_share_men", "Overtime share of men's pay (%)", h["overtime_share_men"]),
        ("ot_share_women", "Overtime share of women's pay (%)", h["overtime_share_women"]), ("groups_tested", "Comparator groups tested", h["groups_tested"]),
        ("groups_flagged", "Groups at 5%+ against women", h["groups_flagged"]), ("groups_adjust", "Groups to adjust", h["groups_adjust"]),
        ("groups_justify", "Groups to justify", h["groups_justify"]), ("below_min", "Full-time below range minimum", h["below_min"]),
        ("above_max", "Above range maximum", h["above_max"]), ("at_max", "At range maximum", h["at_max"]),
        ("gap_cost", "Cost: gap adjustments ($)", float(rq.loc[rq.kind == "Pay-gap group", "cost"].sum())),
        ("min_cost", "Cost: raise to range minimum ($)", float(rq.loc[rq.kind == "Below range minimum", "cost"].sum())),
        ("total_cost", "Total adjustment cost ($)", h["remediation_cost"]),
    ]
    pd.DataFrame([(i + 1, k, lab, round(float(v), 6)) for i, (k, lab, v) in enumerate(ref)],
                 columns=["order", "check_id", "check", "python_value"]).to_csv(OUT / "reconciliation.csv", index=False)
    print("wrote", sorted(x.name for x in OUT.iterdir()))


if __name__ == "__main__":
    main()
