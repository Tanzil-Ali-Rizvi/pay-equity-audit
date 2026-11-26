import numpy as np
import pandas as pd
import pytest

from payequity import data, metrics


def test_sources_load():
    p = data.payroll()
    assert p.groupby("year").size().to_dict() == {2019: 10105, 2020: 9958, 2021: 9907, 2022: 10052, 2023: 10291, 2024: 10398, 2025: 10632}
    assert set(p.gender) == {"F", "M"}
    r = data.ranges()
    assert len(r) == 97 and (r.minimum < r.midpoint).all() and (r.midpoint < r.maximum).all()
    g = data.uk_gpg()
    assert g.year.nunique() == 9 and len(g) > 90_000


def test_published_schedule_values():
    r = data.ranges().set_index("grade")
    assert tuple(r.loc["N40", ["minimum", "midpoint", "maximum"]]) == (158049, 187975, 217901)   # FY26 GSS
    assert tuple(r.loc["M1", ["minimum", "midpoint", "maximum"]]) == (129054, 176467, 223880)    # FY26 MLS
    assert tuple(r.loc["F1", ["minimum", "maximum"]]) == (62102, 93848)                          # IAFF step A to step M


def test_gap_convention():
    men, women = pd.Series([100.0, 100.0]), pd.Series([90.0, 90.0])
    assert metrics.gap(men, women) == pytest.approx(10.0)
    assert metrics.gap(women, men) == pytest.approx(-11.111, abs=1e-3)


def test_ols_recovers_known_gap():
    rng = np.random.default_rng(0)
    n = 4000
    df = pd.DataFrame({"female": rng.integers(0, 2, n), "grade": rng.choice(list("ABCD"), n), "long_service": rng.integers(0, 2, n)})
    grade_effect = df.grade.map({"A": 0.0, "B": 0.2, "C": 0.4, "D": 0.6})
    df["base_salary"] = np.exp(11 + grade_effect + np.log(0.95) * df.female + 0.05 * df.long_service + rng.normal(0, 0.02, n))
    r = metrics.adjusted(df, ["grade", "long_service"])
    assert r["gap"] == pytest.approx(5.0, abs=0.2) and r["ci_low"] < 5.0 < r["ci_high"]


def test_headline_numbers():
    h = metrics.headline()
    assert h["employees"] == 10632 and h["part_time"] == 536 and h["full_time"] == 10096
    assert round(h["adjusted_gap"], 2) == 0.51 and round(h["raw_gap_ft"], 1) == -2.2 and round(h["total_pay_gap_ft"], 1) == 5.1
    assert (h["groups_tested"], h["groups_flagged"], h["groups_adjust"], h["groups_justify"], h["groups_explained"]) == (165, 30, 5, 7, 18)
    assert h["below_min"] == 112 and round(h["remediation_cost"]) == 949336 and h["remediation_people_unique"] == 182


def test_part_time_flag_is_conservative():
    p = data.payroll()
    x = p[(p.year == 2025) & p.has_range & p.likely_part_time]
    assert (x.base_salary < 0.9 * x.minimum).all()


def test_remediation_rules():
    rq = metrics.remediation()
    adj = rq[(rq.kind == "Pay-gap group")]
    assert set(adj.action) == {"Adjust", "Justify", "Explained"}
    assert (adj.loc[adj.action != "Adjust", "cost"] == 0).all()
    assert (adj.loc[adj.action == "Adjust", "unexplained_gap"] >= data.EU_THRESHOLD).all()
    ft = data.full_time()
    for r in adj[adj.action == "Adjust"].itertuples():   # nobody is lifted above the grade maximum
        g = ft[(ft.comparator == r.comparator) & (ft.female == 1)]
        lifted = np.minimum(g.base_salary / (1 - r.unexplained_gap / 100), g.maximum.fillna(np.inf))
        assert (lifted <= g.maximum.fillna(np.inf) + 1e-6).all()
    bm = rq[rq.kind == "Below range minimum"]
    assert bm.people.sum() == 112 and round(bm.cost.sum()) == 293246


def test_trend_and_uk():
    t = metrics.trends()
    assert list(t.year) == list(range(2019, 2026))
    assert round(t.loc[t.year == 2019, "raw_gap_all"].item(), 1) == 6.4
    u = metrics.uk_summary().set_index("year")
    assert u.loc[2025, "median_of_median_gaps"] == pytest.approx(8.0) and u.loc[2017, "median_of_median_gaps"] == pytest.approx(9.3)
    us = metrics.uk_us_parents()
    assert len(us) == 47 and us.median_gap.median() == pytest.approx(14.1)
    assert us.iloc[0].us_parent == "Bank of America"
