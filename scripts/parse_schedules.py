"""Parse Montgomery County FY26 salary schedules (effective July 13, 2025) from the published FY27 PDFs.

Each FY27 PDF prints the FY26 schedule first (left-hand column or first page). Range plans give a minimum, midpoint
and maximum per grade. Step plans (police, fire, corrections, deputy sheriff) give a salary per step; for those the range
is the first step to the top step before longevity, and the midpoint is their average.

Writes data/raw/salary_ranges_fy26.csv: plan, grade, minimum, midpoint, maximum, range_type.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "schedules"
MONEY = re.compile(r"\$([\d,]+)")


def text(name: str) -> list[str]:
    out = subprocess.run(["pdftotext", "-layout", str(SRC / f"FY27-{name}.pdf"), "-"], capture_output=True, text=True, check=True).stdout
    return out.splitlines()


def fy26_half(lines: list[str]) -> list[str]:
    """Keep the FY26 part: the left half of two-column pages, and the first schedule on single-column files."""
    head = next((ln for ln in lines if ln.count("MONTGOMERY COUNTY GOVERNMENT") == 2), None)
    if head:
        cut = head.index("MONTGOMERY COUNTY GOVERNMENT", 5)
        return [ln[:cut] for ln in lines]
    fy27 = next((i for i, ln in enumerate(lines) if "FISCAL YEAR 2027" in ln), len(lines))
    return lines[:fy27]


def money(s: str) -> list[int]:
    return [int(m.replace(",", "")) for m in MONEY.findall(s)]


def range_plan(name: str, plan: str, pattern: str, grade_fix=lambda g: g) -> list[dict]:
    rows = []
    lines = fy26_half(text(name))
    if not any(re.match(pattern, ln) for ln in lines):
        lines = text(name)  # single-column file that prints FY26 after a FY27 heading
    for ln in lines:
        m = re.match(pattern, ln)
        v = money(ln)
        if m and len(v) >= 2:
            g = grade_fix(m.group(1))
            if any(r["grade"] == g for r in rows):
                continue
            if len(v) >= 3 and plan not in ("Fire/Rescue Management",):
                mn, mid, mx = v[0], v[1], v[2]
                if plan in ("Management Leadership Service", "Police Leadership Service"):
                    mx = v[3]  # columns: minimum, midpoint, control point, maximum
            else:
                mn, mx = v[0], v[1]
                mid = round((mn + mx) / 2)
            rows.append({"plan": plan, "grade": g, "minimum": mn, "midpoint": mid, "maximum": mx, "range_type": "range"})
    return rows


def step_plan(name: str, plan: str, grades: list[str], step_rx: str) -> list[dict]:
    """Columns are grades; rows are steps. Minimum = first step, maximum = last step before the longevity rows."""
    cols: dict[str, list[int]] = {g: [] for g in grades}
    for ln in fy26_half(text(name)):
        if "LONGEVITY" in ln.upper():
            break
        if re.match(step_rx, ln):
            vals = list(re.finditer(r"\$([\d,]+)", ln))
            # assign each value to the nearest column by character position
            for mm in vals:
                pos = mm.start()
                idx = min(range(len(grades)), key=lambda i: abs(pos - POS[name][i]))
                cols[grades[idx]].append(int(mm.group(1).replace(",", "")))
    rows = []
    for g, v in cols.items():
        if v:
            rows.append({"plan": plan, "grade": g, "minimum": min(v), "midpoint": round((min(v) + max(v)) / 2), "maximum": max(v),
                         "range_type": "step"})
    return rows


POS: dict[str, list[int]] = {}


def column_positions(name: str, step_rx: str, n: int) -> list[int]:
    """Character positions of the n salary columns, from the first full step row."""
    for ln in fy26_half(text(name)):
        if re.match(step_rx, ln):
            starts = [m.start() for m in re.finditer(r"\$[\d,]+", ln)]
            if len(starts) == n:
                return starts
    raise ValueError(name)


def main() -> None:
    rows: list[dict] = []
    rows += range_plan("GSS", "General Salary Schedule", r"^\s*(N\d+)\s")
    rows += range_plan("OPTSLT", "MCGEO OPT/SLT", r"^\s*(\d{1,2})\s+\$")
    rows += range_plan("MLS", "Management Leadership Service", r"^\s*(M[123])\s")
    rows += range_plan("FRM", "Fire/Rescue Management", r"^\s*(B[346])\s")
    rows += range_plan("PLS", "Police Leadership Service", r"^\s*(A[23])\s")
    rows += range_plan("EX", "Executive", r"^\s*(EX\d)\s")
    rows += range_plan("MD", "Medical Doctor", r"^\s*MD \w+ \((MD\d)\)")
    rows += range_plan("IG", "Inspector General", r"^\s*(IG)\s")
    for name, plan, grades, rx in [
        ("IAFF", "Fire/Rescue Bargaining Unit", ["F1", "F2", "F3", "F4", "B1", "B2"], r"^\s*[A-M]\s+\$"),
        ("FOP", "Police Bargaining Unit", ["P2", "P3", "P4", "P5", "A1"], r"^\s*\d{1,2}\s+\d{1,2}\s+\$"),
        ("CO", "Correctional Officers", ["C3", "C4", "C5", "C6"], r"^\s*\d{1,2}\s+[\d-]+\s+\$"),
        ("DSS", "Deputy Sheriffs", ["G2", "G3", "G4", "D1"], r"^\s*\d{1,2}\s+[\d-]+\s+\$"),
    ]:
        POS[name] = column_positions(name, rx, len(grades))
        rows += step_plan(name, plan, grades, rx)
    df = pd.DataFrame(rows)
    # police officer I covers grades P1 and P2
    p1 = df[df.grade == "P2"].assign(grade="P1")
    df = pd.concat([df, p1], ignore_index=True)
    df.to_csv(ROOT / "data" / "raw" / "salary_ranges_fy26.csv", index=False)
    print(df.to_string())


if __name__ == "__main__":
    main()
