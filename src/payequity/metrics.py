"""Pay-equity and pay-transparency metrics. Every published number comes from here.

Gap convention (UK and EU reporting): gap % = (men's pay - women's pay) / men's pay x 100. Positive = women paid less.

Adjusted gap: OLS of log base salary on a female indicator plus grade, department and long-service controls, on full-time
employees only. The female coefficient b converts to a gap of (1 - exp(b)) x 100. Standard errors are heteroskedasticity-
robust (HC1).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
from scipy import stats

from . import data as d

GROUP_COLS = ["department", "department_name", "grade", "comparator", "family"]


# ---------------------------------------------------------------- core statistics
def gap(men: pd.Series, women: pd.Series, how: str = "median") -> float:
    m, w = (men.median(), women.median()) if how == "median" else (men.mean(), women.mean())
    return float((m - w) / m * 100) if m else float("nan")


def ols(y: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """OLS with HC1 robust standard errors. Returns coefficients, standard errors and R-squared."""
    XtX_inv = np.linalg.pinv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    resid = y - X @ beta
    n, k = X.shape
    meat = (X * resid[:, None] ** 2).T @ X
    cov = XtX_inv @ meat @ XtX_inv * n / max(n - k, 1)
    r2 = 1 - (resid @ resid) / ((y - y.mean()) @ (y - y.mean()))
    return beta, np.sqrt(np.clip(np.diag(cov), 0, None)), float(r2)


def design(df: pd.DataFrame, controls: list[str]) -> np.ndarray:
    parts = [np.ones(len(df)), df["female"].to_numpy(float)]
    for c in controls:
        if c == "long_service":
            parts.append(df["long_service"].to_numpy(float))
        else:
            dummies = pd.get_dummies(df[c].astype(str), drop_first=True, dtype=float)
            parts.extend(dummies.to_numpy().T)
    return np.column_stack(parts)


def adjusted(df: pd.DataFrame, controls: list[str], value: str = "base_salary") -> dict:
    y = np.log(df[value].to_numpy(float))
    beta, se, r2 = ols(y, design(df, controls))
    b, s = beta[1], se[1]
    lo, hi = b - 1.96 * s, b + 1.96 * s
    return {"gap": float((1 - np.exp(b)) * 100), "ci_low": float((1 - np.exp(hi)) * 100), "ci_high": float((1 - np.exp(lo)) * 100),
            "p_value": float(2 * stats.norm.sf(abs(b / s))) if s > 0 else float("nan"), "r2": r2, "n": int(len(df))}


CONTROLS_FULL = ["grade", "department", "long_service"]


# ---------------------------------------------------------------- headline
@lru_cache(maxsize=8)
def headline(year: int = d.LATEST) -> dict:
    allp = d.payroll()
    a = allp[allp["year"] == year]
    ft = d.full_time(year)
    men, women = ft[ft.female == 0], ft[ft.female == 1]
    adj = adjusted(ft, CONTROLS_FULL)
    cg = comparator_groups(year)
    rq = remediation(year)
    pt = a[a["likely_part_time"]]
    out = {
        "year": year, "employees": int(len(a)), "women": int(a.female.sum()), "women_share": float(a.female.mean() * 100),
        "part_time": int(len(pt)), "part_time_women_share": float(pt.female.mean() * 100) if len(pt) else 0.0,
        "full_time": int(len(ft)), "payroll_base": float(a.base_salary.sum()), "payroll_total": float(a.total_pay.sum()),
        "raw_gap_all": gap(a[a.female == 0].base_salary, a[a.female == 1].base_salary),
        "raw_gap_ft": gap(men.base_salary, women.base_salary), "raw_mean_gap_ft": gap(men.base_salary, women.base_salary, "mean"),
        "median_men_ft": float(men.base_salary.median()), "median_women_ft": float(women.base_salary.median()),
        "adjusted_gap": adj["gap"], "adjusted_ci_low": adj["ci_low"], "adjusted_ci_high": adj["ci_high"], "adjusted_p": adj["p_value"],
        "adjusted_r2": adj["r2"],
        "total_pay_gap_ft": gap(men.total_pay, women.total_pay), "overtime_share_men": float(men.overtime_pay.sum() / men.total_pay.sum() * 100),
        "overtime_share_women": float(women.overtime_pay.sum() / women.total_pay.sum() * 100),
        "overtime_total": float(a.overtime_pay.sum()),
        "groups_tested": int(len(cg)), "groups_flagged": int(cg["flag"].sum()), "groups_flagged_women_paid_more": int((cg["gap"] <= -d.EU_THRESHOLD).sum()),
        "employees_in_flagged_groups": int(cg.loc[cg["flag"], "employees"].sum()),
        "groups_adjust": int((cg["action"] == "Adjust").sum()), "groups_justify": int((cg["action"] == "Justify").sum()),
        "groups_explained": int((cg["action"] == "Explained").sum()),
        "groups_significant_women_less": int(((cg["gap"] >= d.EU_THRESHOLD) & (cg["p_value"] < 0.05)).sum()),
        "groups_significant_men_less": int(((cg["gap"] <= -d.EU_THRESHOLD) & (cg["p_value"] < 0.05)).sum()),
        "below_min": int(a["below_min"].sum()), "above_max": int(a["above_max"].sum()), "at_max": int(a["at_max"].sum()),
        "with_range": int(a["has_range"].sum()),
        "remediation_cost": float(rq["cost"].sum()), "remediation_people": int(rq["people"].sum()),
        "remediation_gap_cost": float(rq.loc[rq.kind == "Pay-gap group", "cost"].sum()),
        "remediation_min_cost": float(rq.loc[rq.kind == "Below range minimum", "cost"].sum()),
        "remediation_pct_payroll": float(rq["cost"].sum() / a.base_salary.sum() * 100),
    }
    ft = d.full_time(year)
    adj = cg.loc[cg["action"] == "Adjust", ["comparator", "unexplained_gap"]]
    w = ft[(ft.female == 1)].merge(adj, on="comparator")
    gap_keys = set(w.loc[np.minimum(w.base_salary / (1 - w.unexplained_gap / 100), w["maximum"].fillna(np.inf)) > w.base_salary, "employee_key"])
    out["remediation_people_unique"] = len(gap_keys | set(ft.loc[ft["below_min"], "employee_key"]))
    rp = a.loc[a["has_range"] & ~a["likely_part_time"], "compa_ratio"]
    out["median_compa_ratio"] = float(rp.median()) if rp.notna().any() else float("nan")
    return out


def decomposition(year: int = d.LATEST) -> pd.DataFrame:
    """How the gap shrinks as controls are added (each row adds one control)."""
    ft = d.full_time(year)
    steps = [("Raw (full-time)", []), ("+ grade", ["grade"]), ("+ department", ["grade", "department"]),
             ("+ long service", CONTROLS_FULL)]
    rows = []
    for label, ctrl in steps:
        r = adjusted(ft, ctrl)
        rows.append({"step": label, **r})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- comparator groups (same department, same grade)
@lru_cache(maxsize=8)
def comparator_groups(year: int = d.LATEST) -> pd.DataFrame:
    ft = d.full_time(year)
    rows = []
    for key, g in ft.groupby("comparator"):
        men, women = g[g.female == 0].base_salary, g[g.female == 1].base_salary
        if len(men) < d.MIN_GROUP or len(women) < d.MIN_GROUP:
            continue
        p = stats.mannwhitneyu(men, women, alternative="two-sided").pvalue
        gp = gap(men, women)
        r0 = g.iloc[0]
        ctrl = ["long_service"] if g.long_service.nunique() > 1 else []
        un = adjusted(g, ctrl)
        rows.append({"comparator": key, "department": r0.department, "department_name": r0.department_name, "grade": r0.grade,
                     "family": r0.family, "employees": len(g), "men": len(men), "women": len(women),
                     "median_men": float(men.median()), "median_women": float(women.median()), "gap": gp, "p_value": float(p),
                     "long_service_men": float(g[g.female == 0].long_service.mean() * 100),
                     "long_service_women": float(g[g.female == 1].long_service.mean() * 100),
                     "unexplained_gap": un["gap"], "unexplained_p": un["p_value"],
                     "women_at_min": int((g[g.female == 1].base_salary - g[g.female == 1].minimum).abs().le(0.5).sum()),
                     "men_at_min": int((g[g.female == 0].base_salary - g[g.female == 0].minimum).abs().le(0.5).sum()),
                     "flag": bool(gp >= d.EU_THRESHOLD)})
    out = pd.DataFrame(rows)
    out["action"] = np.select(
        [~out["flag"], (out["unexplained_gap"] >= d.EU_THRESHOLD) & (out["unexplained_p"] < 0.05), out["unexplained_gap"] >= d.EU_THRESHOLD],
        ["None", "Adjust", "Justify"], default="Explained")
    return out.sort_values("gap", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------- remediation: what it would cost to fix
@lru_cache(maxsize=8)
def remediation(year: int = d.LATEST) -> pd.DataFrame:
    """Review queue. Two kinds of item:
    - pay-gap group: in a comparator group with a gap of 5%+, raise each woman below the men's median to that median (capped at
      the grade maximum where one exists);
    - below minimum: any full-time employee paid under the published grade minimum is raised to the minimum.
    """
    ft = d.full_time(year)
    cg = comparator_groups(year)
    items = []
    for r in cg[cg["action"] != "None"].itertuples():
        g = ft[(ft.comparator == r.comparator) & (ft.female == 1)]
        cost, people = 0.0, 0
        if r.action == "Adjust":   # raise each woman by the unexplained gap, capped at the grade maximum
            cap = g["maximum"].fillna(np.inf)
            new = np.minimum(g.base_salary / (1 - r.unexplained_gap / 100), cap)
            lift = (new - g.base_salary).clip(lower=0)
            cost, people = float(lift.sum()), int((lift > 0).sum())
        pv = "p < 0.001" if r.unexplained_p < 0.001 else f"p = {r.unexplained_p:.3f}"
        why = {"Adjust": f"{r.unexplained_gap:.1f}% unexplained after long service ({pv}): adjust",
               "Justify": f"{r.unexplained_gap:.1f}% unexplained but not statistically clear: document a gender-neutral reason",
               "Explained": f"long service explains it ({r.unexplained_gap:.1f}% left)"}[r.action]
        items.append({"id": f"PG-{r.department}-{r.grade}", "kind": "Pay-gap group", "action": r.action, "comparator": r.comparator,
                      "department": r.department, "department_name": r.department_name, "grade": r.grade, "family": r.family, "people": people,
                      "cost": cost, "gap": r.gap, "unexplained_gap": r.unexplained_gap, "p_value": r.unexplained_p, "women": r.women, "men": r.men,
                      "detail": f"Women paid {r.gap:.1f}% less than men in the same department and grade ({r.women} women, {r.men} men); {why}"})
    bm = ft[ft["below_min"]]
    for key, g in bm.groupby("comparator"):
        r0 = g.iloc[0]
        cost = float((g["minimum"] - g["base_salary"]).sum())
        items.append({"id": f"BM-{r0.department}-{r0.grade}", "kind": "Below range minimum", "action": "Adjust", "comparator": key, "department": r0.department,
                      "department_name": r0.department_name, "grade": r0.grade, "family": r0.family, "people": int(len(g)), "cost": cost,
                      "gap": float("nan"), "unexplained_gap": float("nan"), "p_value": float("nan"), "women": int(g.female.sum()), "men": int((1 - g.female).sum()),
                      "detail": f"{len(g)} full-time employee{'s' if len(g) > 1 else ''} paid below the published grade minimum"})
    out = pd.DataFrame(items)
    if out.empty:
        return out
    out["action_order"] = out["action"].map({"Adjust": 0, "Justify": 1, "Explained": 2})
    return out.sort_values(["action_order", "cost", "gap"], ascending=[True, False, False]).drop(columns="action_order").reset_index(drop=True)


# ---------------------------------------------------------------- ranges and transparency
def range_summary(year: int = d.LATEST) -> pd.DataFrame:
    a = d.payroll()
    a = a[(a.year == year) & a.has_range & ~a.likely_part_time]
    rows = []
    for fam, g in a.groupby("family"):
        men, women = g[g.female == 0], g[g.female == 1]
        rows.append({"family": fam, "employees": len(g), "women_share": float(g.female.mean() * 100),
                     "median_compa_ratio": float(g.compa_ratio.median()), "compa_men": float(men.compa_ratio.median()) if len(men) else np.nan,
                     "compa_women": float(women.compa_ratio.median()) if len(women) else np.nan,
                     "below_min": int(g.below_min.sum()), "above_max": int(g.above_max.sum()), "at_max_share": float(g.at_max.mean() * 100),
                     "range_type": g.range_type.iloc[0]})
    return pd.DataFrame(rows).sort_values("employees", ascending=False).reset_index(drop=True)


def compa_by_gender_within_grade(year: int = d.LATEST) -> dict:
    """Paired comparison: in grades with 3+ women and 3+ men, median compa-ratio women minus men."""
    a = d.payroll()
    a = a[(a.year == year) & a.has_range & ~a.likely_part_time]
    diffs = []
    for gr, g in a.groupby("grade"):
        w, m = g[g.female == 1].compa_ratio, g[g.female == 0].compa_ratio
        if len(w) >= d.MIN_GROUP and len(m) >= d.MIN_GROUP:
            diffs.append(w.median() - m.median())
    diffs = np.array(diffs)
    p = stats.wilcoxon(diffs).pvalue if len(diffs) > 5 else float("nan")
    return {"grades": int(len(diffs)), "median_diff": float(np.median(diffs)), "women_lower": int((diffs < 0).sum()),
            "women_higher": int((diffs > 0).sum()), "p_value": float(p)}


# ---------------------------------------------------------------- overtime
def overtime(year: int = d.LATEST) -> dict:
    a = d.payroll()
    a = a[a.year == year]
    ot = a.overtime_pay.sort_values(ascending=False)
    top = int(np.ceil(len(a) * 0.10))
    ft = a[~a.likely_part_time]
    by_dept = a.groupby("department_name").overtime_pay.sum().sort_values(ascending=False)
    return {"total": float(a.overtime_pay.sum()), "share_of_pay": float(a.overtime_pay.sum() / a.total_pay.sum() * 100),
            "top10_share": float(ot.head(top).sum() / ot.sum() * 100), "earners": int((a.overtime_pay > 0).sum()),
            "base_gap_ft": gap(ft[ft.female == 0].base_salary, ft[ft.female == 1].base_salary),
            "total_gap_ft": gap(ft[ft.female == 0].total_pay, ft[ft.female == 1].total_pay),
            "top_departments": [{"department": k, "overtime": float(v), "share": float(v / a.overtime_pay.sum() * 100)} for k, v in by_dept.head(5).items()],
            "median_ot_men": float(ft[ft.female == 0].overtime_pay.median()), "median_ot_women": float(ft[ft.female == 1].overtime_pay.median()),
            "mean_ot_men": float(ft[ft.female == 0].overtime_pay.mean()), "mean_ot_women": float(ft[ft.female == 1].overtime_pay.mean())}


# ---------------------------------------------------------------- trends and departments
@lru_cache(maxsize=1)
def trends() -> pd.DataFrame:
    rows = []
    for y in sorted(d.payroll().year.unique()):
        a = d.payroll()
        a = a[a.year == y]
        ft = d.full_time(y)
        adj = adjusted(ft, CONTROLS_FULL)
        rows.append({"year": int(y), "employees": len(a), "women_share": float(a.female.mean() * 100),
                     "raw_gap_all": gap(a[a.female == 0].base_salary, a[a.female == 1].base_salary),
                     "raw_gap_ft": gap(ft[ft.female == 0].base_salary, ft[ft.female == 1].base_salary),
                     "adjusted_gap": adj["gap"], "adjusted_ci_low": adj["ci_low"], "adjusted_ci_high": adj["ci_high"],
                     "total_pay_gap_ft": gap(ft[ft.female == 0].total_pay, ft[ft.female == 1].total_pay),
                     "overtime_total": float(a.overtime_pay.sum()), "median_base": float(a.base_salary.median())})
    return pd.DataFrame(rows)


def departments(year: int = d.LATEST) -> pd.DataFrame:
    ft = d.full_time(year)
    a = d.payroll()
    a = a[a.year == year]
    cg = comparator_groups(year)
    rq = remediation(year)
    rows = []
    for dep, g in ft.groupby("department"):
        men, women = g[g.female == 0], g[g.female == 1]
        if len(men) < d.MIN_GROUP or len(women) < d.MIN_GROUP:
            adj = {"gap": np.nan, "p_value": np.nan}
        else:
            adj = adjusted(g, ["grade", "long_service"]) if g.grade.nunique() > 1 else {"gap": gap(men.base_salary, women.base_salary), "p_value": np.nan}
        c = cg[cg.department == dep]
        r = rq[rq.department == dep] if not rq.empty else rq
        flagged = int(c["flag"].sum())
        to_adjust = int((c["action"] == "Adjust").sum())
        adj_gap = adj["gap"]
        status = ("Adjust" if to_adjust else "Review" if int((c["action"] == "Justify").sum()) or (not np.isnan(adj_gap) and adj_gap >= d.EU_THRESHOLD)
                  else "Watch" if (not np.isnan(adj_gap) and adj_gap >= 2) else "Equitable")
        rows.append({"department": dep, "department_name": g.department_name.iloc[0], "employees": int((a.department == dep).sum()),
                     "full_time": len(g), "women_share": float(g.female.mean() * 100),
                     "raw_gap": gap(men.base_salary, women.base_salary) if len(men) and len(women) else np.nan,
                     "adjusted_gap": float(adj["gap"]), "adjusted_p": float(adj["p_value"]), "groups_tested": len(c),
                     "groups_flagged": flagged, "groups_adjust": to_adjust,
                     "remediation_cost": float(r["cost"].sum()) if len(r) else 0.0, "below_min": int(g.below_min.sum()), "status": status})
    return pd.DataFrame(rows).sort_values("employees", ascending=False).reset_index(drop=True)


def employee_view(year: int = d.LATEST) -> pd.DataFrame:
    """Per-employee table for the dashboards: position in range plus the comparator-group context."""
    a = d.payroll()
    a = a[a.year == year].copy()
    cg = comparator_groups(year).set_index("comparator")
    a["group_gap"] = a["comparator"].map(cg["gap"])
    a["group_flag"] = a["comparator"].map(cg["flag"]).fillna(False).astype(bool)
    a["group_median_men"] = a["comparator"].map(cg["median_men"])
    return a


# ---------------------------------------------------------------- UK benchmark
def uk_summary() -> pd.DataFrame:
    g = d.uk_gpg()
    rows = []
    for y, f in g.groupby("year"):
        u = f[f.us_parent.notna()]
        rows.append({"year": int(y), "reporting_year": f.reporting_year.iloc[0], "employers": len(f),
                     "median_of_median_gaps": float(f.median_gap.median()), "share_gap_5plus": float((f.median_gap >= d.EU_THRESHOLD).mean() * 100),
                     "share_women_paid_more": float((f.median_gap < 0).mean() * 100),
                     "us_employers": len(u), "us_median_of_median_gaps": float(u.median_gap.median()) if len(u) else np.nan,
                     "us_share_gap_5plus": float((u.median_gap >= d.EU_THRESHOLD).mean() * 100) if len(u) else np.nan,
                     "median_female_top_q": float(f.female_top_q.median()), "median_female_lower_q": float(f.female_lower_q.median())})
    return pd.DataFrame(rows)


def uk_sectors(year: int | None = None) -> pd.DataFrame:
    g = d.uk_gpg()
    y = year or int(g.year.max())
    f = g[(g.year == y) & ~g.sector.isin(["Not stated"])]
    s = f.groupby("sector").agg(employers=("median_gap", "size"), median_gap=("median_gap", "median"),
                                share_gap_5plus=("median_gap", lambda x: (x >= d.EU_THRESHOLD).mean() * 100),
                                female_top_q=("female_top_q", "median"), female_lower_q=("female_lower_q", "median")).reset_index()
    return s[s.employers >= 30].sort_values("median_gap", ascending=False).reset_index(drop=True)


def uk_us_parents(year: int | None = None) -> pd.DataFrame:
    g = d.uk_gpg()
    y = year or int(g.year.max())
    f = g[(g.year == y) & g.us_parent.notna()]
    # one row per parent: the largest reporting entity (by size band order), then highest headcount band
    f = f.assign(size_rank=f["size"].map({s: i for i, s in enumerate(d.SIZE_ORDER)}).fillna(0))
    f = f.sort_values(["us_parent", "size_rank"], ascending=[True, False]).drop_duplicates("us_parent")
    first = g[g.us_parent.notna()].sort_values("year").drop_duplicates("us_parent").set_index("us_parent")
    f = f.assign(first_year=f.us_parent.map(first["year"]), first_median_gap=f.us_parent.map(first["median_gap"]))
    cols = ["us_parent", "employer", "size", "sector", "median_gap", "mean_gap", "median_bonus_gap", "female_top_q", "female_lower_q",
            "first_year", "first_median_gap"]
    return f[cols].sort_values("median_gap", ascending=False).reset_index(drop=True)


def uk_quartile_gap(year: int | None = None) -> float:
    """Median employer: women's share of the lowest-paid quarter minus their share of the top quarter (points)."""
    g = d.uk_gpg()
    y = year or int(g.year.max())
    f = g[g.year == y]
    return float((f.female_lower_q - f.female_top_q).median())
