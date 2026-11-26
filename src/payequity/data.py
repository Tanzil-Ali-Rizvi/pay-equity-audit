"""Load and clean the three public sources.

1. Montgomery County, MD employee salaries, calendar years 2019-2025 (data.montgomerycountymd.gov): one row per active,
   permanent employee with department, division, grade, gender, annual base salary, overtime pay and longevity pay.
2. The county's FY26 salary schedules (effective July 13, 2025), parsed by scripts/parse_schedules.py into a minimum,
   midpoint and maximum per grade.
3. UK gender pay gap reports, 2017-18 to 2025-26 (gender-pay-gap.service.gov.uk): every UK employer with 250+ staff.

The salary file has no hours or FTE field, and part-time base salaries are prorated. A base salary below 90% of the grade
minimum is therefore treated as likely part-time and kept out of like-for-like comparisons (see likely_part_time).
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
LATEST = 2025
EU_THRESHOLD = 5.0          # EU Pay Transparency Directive: an unexplained gap of 5%+ in a worker category triggers a joint pay assessment
MIN_GROUP = 3               # women and men needed in a comparator group before its gap is reported
PART_TIME_RATIO = 0.90      # base below 90% of the grade minimum = likely prorated part-time pay

PLAN_FAMILY = {
    "General Salary Schedule": "Non-represented (GSS)", "MCGEO OPT/SLT": "Office, professional & trades (MCGEO)",
    "Management Leadership Service": "Managers (MLS)", "Executive": "Executives", "Medical Doctor": "Medical doctors",
    "Inspector General": "Executives", "Fire/Rescue Bargaining Unit": "Fire & rescue", "Fire/Rescue Management": "Fire & rescue",
    "Police Bargaining Unit": "Police", "Police Leadership Service": "Police", "Correctional Officers": "Corrections",
    "Deputy Sheriffs": "Sheriff",
}


@lru_cache(maxsize=1)
def ranges() -> pd.DataFrame:
    r = pd.read_csv(RAW / "salary_ranges_fy26.csv", dtype={"grade": str})
    r["family"] = r["plan"].map(PLAN_FAMILY)
    r["range_spread"] = r["maximum"] / r["minimum"] - 1
    return r


@lru_cache(maxsize=1)
def payroll() -> pd.DataFrame:
    """All years, one row per employee-year, with range fields for grades that have a published FY26 range."""
    d = pd.read_csv(RAW / "mc_employee_salaries_2019_2025.csv", dtype={"grade": str})
    d = d.dropna(subset=["base_salary", "gender"]).copy()
    d["grade"] = d["grade"].fillna("NA").str.strip()
    d["female"] = (d["gender"] == "F").astype(int)
    for c in ("overtime_pay", "longevity_pay"):
        d[c] = d[c].fillna(0.0)
    d["total_pay"] = d["base_salary"] + d["overtime_pay"] + d["longevity_pay"]
    d["long_service"] = (d["longevity_pay"] > 0).astype(int)   # longevity pay starts at 16-17 years of service
    d["department_name"] = d["department_name"].str.strip()
    d["division"] = d["division"].str.strip()
    d = d.merge(ranges()[["grade", "plan", "family", "minimum", "midpoint", "maximum", "range_type"]], on="grade", how="left")
    d["has_range"] = d["minimum"].notna()
    # likely part-time: prorated base. For grades without a published range, use 70% of the grade-year median.
    grade_med = d.groupby(["year", "grade"])["base_salary"].transform("median")
    d["likely_part_time"] = np.where(d["has_range"], d["base_salary"] < PART_TIME_RATIO * d["minimum"],
                                     d["base_salary"] < 0.70 * grade_med)
    d["family"] = d["family"].fillna(pd.Series(np.where(d["grade"].str.match(r"^T\d"), "Transit (no published range)", "Other (no published range)"), index=d.index))
    d["comparator"] = d["department"].str.strip() + " | " + d["grade"]
    # range measures only make sense against the current (FY26) schedule
    cur = d["year"] == LATEST
    d["compa_ratio"] = np.where(cur & d["has_range"], d["base_salary"] / d["midpoint"], np.nan)
    d["range_position"] = np.where(cur & d["has_range"], (d["base_salary"] - d["minimum"]) / (d["maximum"] - d["minimum"]), np.nan)
    d["below_min"] = cur & d["has_range"] & ~d["likely_part_time"] & (d["base_salary"] < d["minimum"] - 0.5)
    d["above_max"] = cur & d["has_range"] & (d["base_salary"] > d["maximum"] + 0.5)
    d["at_max"] = cur & d["has_range"] & ((d["base_salary"] - d["maximum"]).abs() <= 0.5)
    d["employee_id"] = d.groupby("year").cumcount() + 1
    d["employee_key"] = d["year"].astype(str) + "-" + d["employee_id"].astype(str).str.zfill(5)
    return d


def full_time(year: int | None = LATEST) -> pd.DataFrame:
    d = payroll()
    if year is not None:
        d = d[d["year"] == year]
    return d[~d["likely_part_time"]].copy()


# ---------------------------------------------------------------- UK gender pay gap reports
SIZE_ORDER = ["Less than 250", "250 to 499", "500 to 999", "1000 to 4999", "5000 to 19,999", "20,000 or more", "Not Provided"]
SIC_SECTION = [(1, 3, "Agriculture"), (5, 9, "Mining & energy"), (10, 33, "Manufacturing"), (35, 39, "Utilities"),
               (41, 43, "Construction"), (45, 47, "Retail & wholesale"), (49, 53, "Transport"), (55, 56, "Hospitality"),
               (58, 63, "Information & tech"), (64, 66, "Finance & insurance"), (68, 68, "Real estate"),
               (69, 75, "Professional services"), (77, 82, "Admin & support"), (84, 84, "Public administration"),
               (85, 85, "Education"), (86, 88, "Health & social care"), (90, 93, "Arts & recreation"), (94, 96, "Other services"),
               (97, 99, "Other services")]

# UK employing arms of US-headquartered companies, matched on the reported employer name (documented in data/README.md)
US_PARENTS = {
    "Alphabet (Google)": r"^GOOGLE UK", "Amazon": r"^AMAZON UK SERVICES", "Apple": r"^APPLE \(UK\)|^APPLE EUROPE",
    "Microsoft": r"^MICROSOFT LIMITED", "Meta": r"^FACEBOOK UK|^META PLATFORMS", "IBM": r"^IBM UNITED KINGDOM LIMITED",
    "Oracle": r"^ORACLE CORPORATION UK", "Salesforce": r"^SALESFORCE\.COM|^SALESFORCE UK", "Cisco": r"^CISCO INTERNATIONAL",
    "Accenture": r"^ACCENTURE \(UK\)", "JPMorgan Chase": r"^J\.?P\.? ?MORGAN SECURITIES|^JPMORGAN CHASE BANK",
    "Goldman Sachs": r"^GOLDMAN SACHS INTERNATIONAL$", "Morgan Stanley": r"^MORGAN STANLEY & CO\.? INTERNATIONAL",
    "Citigroup": r"^CITIGROUP GLOBAL MARKETS LIMITED", "Bank of America": r"^MERRILL LYNCH INTERNATIONAL|^BANK OF AMERICA EUROPE",
    "BlackRock": r"^BLACKROCK INVESTMENT MANAGEMENT \(UK\)", "American Express": r"^AMERICAN EXPRESS SERVICES EUROPE",
    "Mastercard": r"^MASTERCARD UK", "Visa": r"^VISA EUROPE (MANAGEMENT SERVICES|SERVICES)", "PayPal": r"^PAYPAL UK",
    "McDonald's": r"^MCDONALD'S RESTAURANTS LIMITED", "Starbucks": r"^STARBUCKS COFFEE COMPANY \(UK\)",
    "Walt Disney": r"^THE WALT DISNEY COMPANY LIMITED|^DISNEY", "Pfizer": r"^PFIZER LIMITED", "Johnson & Johnson": r"^JOHNSON & JOHNSON",
    "Procter & Gamble": r"^PROCTER & GAMBLE", "PepsiCo": r"^PEPSICO INTERNATIONAL|^WALKERS SNACKS", "Coca-Cola (US)": r"^COCA-COLA SERVICES",
    "Mondelez": r"^MONDELEZ UK", "Kellogg's": r"^KELLOGG (COMPANY|MARKETING)", "KBR": r"^KELLOGG BROWN & ROOT",
    "Mars": r"^MARS WRIGLEY|^MARS UK", "Nike": r"^NIKE \(UK\)",
    "Gap": r"^GAP \(UK\)", "TK Maxx (TJX)": r"^TJX UK", "Costco": r"^COSTCO WHOLESALE UK", "Dell": r"^DELL CORPORATION LIMITED",
    "HP": r"^HP INC UK|^HEWLETT-PACKARD LIMITED", "Intel": r"^INTEL CORPORATION \(UK\)", "Uber": r"^UBER (BRITANNIA|LONDON)",
    "Netflix": r"^NETFLIX", "Boeing": r"^BOEING DEFENCE UK", "Lockheed Martin": r"^LOCKHEED MARTIN UK", "Caterpillar": r"^CATERPILLAR \(U\.?K\.?\)",
    "3M": r"^3M UNITED KINGDOM", "General Electric": r"^GE (HEALTHCARE|AVIATION|ENERGY)", "Honeywell": r"^HONEYWELL",
    "Marriott": r"^MARRIOTT HOTELS|^MARRIOTT INTERNATIONAL", "Hilton": r"^HILTON (UK|WORLDWIDE)", "UPS": r"^UNITED PARCEL SERVICE",
    "FedEx": r"^FEDERAL EXPRESS EUROPE|^FEDEX UK", "Bloomberg": r"^BLOOMBERG L\.?P|^BLOOMBERG FINANCE",
    "S&P Global": r"^S&P GLOBAL", "Moody's": r"^MOODY'S INVESTORS SERVICE",
}


def _sector(sic: str) -> str:
    codes = re.findall(r"\d+", str(sic))
    if not codes:
        return "Not stated"
    if codes[0] == "1":
        return "Public sector"
    two = int(codes[0].zfill(5)[:2])
    for lo, hi, name in SIC_SECTION:
        if lo <= two <= hi:
            return name
    return "Not stated"


@lru_cache(maxsize=1)
def uk_gpg() -> pd.DataFrame:
    frames = []
    for path in sorted((RAW / "uk_gpg").glob("uk_gpg_*.csv")):
        y = int(re.search(r"(\d{4})", path.name).group(1))
        f = pd.read_csv(path, dtype={"SicCodes": str, "EmployerId": str})
        f["year"] = y
        frames.append(f)
    g = pd.concat(frames, ignore_index=True)
    g = g.rename(columns={"DiffMeanHourlyPercent": "mean_gap", "DiffMedianHourlyPercent": "median_gap", "DiffMeanBonusPercent": "mean_bonus_gap",
                          "DiffMedianBonusPercent": "median_bonus_gap", "MaleBonusPercent": "male_bonus_pct",
                          "FemaleBonusPercent": "female_bonus_pct", "FemaleTopQuartile": "female_top_q", "FemaleLowerQuartile": "female_lower_q",
                          "FemaleLowerMiddleQuartile": "female_lower_mid_q", "FemaleUpperMiddleQuartile": "female_upper_mid_q",
                          "EmployerSize": "size", "EmployerName": "employer", "EmployerId": "employer_id"})
    g["reporting_year"] = g["year"].astype(str) + "-" + (g["year"] + 1).astype(str).str[-2:]
    g["sector"] = g["SicCodes"].map(_sector)
    g["female_overall"] = g[["female_lower_q", "female_lower_mid_q", "female_upper_mid_q", "female_top_q"]].mean(axis=1)
    g["us_parent"] = None
    for parent, rx in US_PARENTS.items():
        hit = g["employer"].str.upper().str.match(rx) & g["us_parent"].isna()
        g.loc[hit, "us_parent"] = parent
    g["public_sector"] = g["sector"].eq("Public administration")
    return g
