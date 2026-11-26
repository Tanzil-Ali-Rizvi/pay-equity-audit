# Power BI report

Nine pages at 1280 x 790, in the project's monochrome look: a soft-grey canvas, white rounded cards, ink type, a lime
accent, and red only for problems.

| Page | What it shows |
|---|---|
| Executive Overview | Six KPIs, gap trend 2019-2025 against the EU 5% line, adjustment cost by department, the job groups that need a decision, read-out |
| Governance & QA | 21 headline figures, DAX vs Python, with PASS/REVIEW; rows by governance label; data rules |
| Job Groups | All 165 tested department-grade groups: medians, raw gap, unexplained gap and action, with department and pay-family slicers |
| Pay Ranges | Compa-ratio by pay family and gender, below-minimum staff by department, range summary |
| Overtime & Total Pay | Overtime by department, the step-by-step regression, base vs total-pay gap by department |
| Market Benchmark | UK arms of 47 US companies, UK median gap by reporting year, why the EU directive matters |
| Cohort Analysis | Heatmap of the gap by pay family and salary band, staff and women's share by band, cohort summary, gender mix |
| How This Dashboard Works | Build log, page guide, key rules, open items for HR |
| Model Guide | Every table and key measure: what it does, why, and the question it answers (with slicers) |

## Built as code

| File | What it does |
|---|---|
| `../scripts/export_powerbi.py` | Writes `data/employees.csv` (10,632 raw rows), `ranges.csv`, `group_stats.csv` (Python per-group regression), `trend.csv`, `findings.csv`, the UK tables and `reconciliation.csv` (21 Python reference values) |
| `build_pbip.py` | Generates `PayEquityAudit/`: the TMDL semantic model (Power Query source -> staging -> fact, 11 tables, 2 relationships, 73 measures in numbered folders) and the PBIR report (9 pages, theme) |

**Model.** `Employees` is the fact table. In Power Query it:

- joins each employee to the FY26 grade range;
- flags likely part-time pay (under 90% of the grade minimum, or 70% of the grade median where no range is published);
- builds the comparator group (department | grade);
- computes compa-ratio, range position, and the below-minimum, at-maximum and above-maximum flags;
- computes the lift to the range minimum and a salary band;
- adds a governance label (Include / Exclude / Check) with a Needs Review flag.

`Groups` and `Departments` are dimensions. `Groups` carries the Python long-service regression result for each group,
because a per-group regression is not a DAX job.

**Measures** (numbered folders): 01 Core, 02 Pay Gaps, 03 Comparator Groups, 04 Pay Ranges, 05 Overtime, 06 Adjustment
Cost, 07 Departments, 08 Market Benchmark, 09 Cohorts, 10 Governance & QA, 11 Chart Helpers. The group test, the
Adjust/Justify/Explained action and the capped adjustment cost are DAX, so they respond to every slicer.

**Portability.** After the final refresh, every table that reads a CSV is excluded from model refresh, so the data lives
inside the .pbix and the file opens on any Windows PC.
