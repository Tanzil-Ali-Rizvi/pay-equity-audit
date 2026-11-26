# Data

All three sources are public. Raw files are kept unchanged in `data/raw/`, except that the salary file combines the seven
yearly releases into one CSV.

| File | Source | What it holds |
|---|---|---|
| `mc_employee_salaries_2019_2025.csv` | Montgomery County, MD open data portal: "Employee Salaries - 2019" to "- 2025" (Socrata ids `qatd-z57d`, `he7s-ebwb`, `kmkb-bmhe`, `njz9-yp4y`, `iv8c-428b`, `2nq6-auk8`, `4rpu-n3ya`) | 71,343 employee-years: every active, permanent county employee each calendar year, with department, division, grade, gender, annual base salary, overtime pay and longevity pay |
| `schedules/FY27-*.pdf` | Montgomery County Office of Human Resources salary schedules (assets.montgomerycountymd.gov/files/2026-06/) | Twelve pay plans. Each PDF prints the FY26 schedule (effective July 13, 2025) next to FY27 |
| `salary_ranges_fy26.csv` | Parsed from the PDFs by `scripts/parse_schedules.py` | Minimum, midpoint and maximum for 97 grades in 12 pay plans |
| `uk_gpg/uk_gpg_2017.csv` ... `uk_gpg_2025.csv` | UK Government gender pay gap service (gender-pay-gap.service.gov.uk/viewing/download) | 94,209 employer reports, 2017-18 to 2025-26: every UK employer with 250+ staff |

Retrieved 26 November 2026.

## Rules applied

- **Full-time only for like-for-like pay.** The salary file has no hours field, and part-time base salaries are prorated.
  A base salary below 90% of the grade's published minimum is treated as likely part-time. In 2025 that is 536 people;
  71% of them are women. For the 8% of employees in grades without a published range (mainly transit bus operators, grades
  T1 and T2), the test is below 70% of the grade-year median.
- **Comparator group = same department and same grade.** The file has no job titles, so grade within department is the
  "same or equal-value work" group. A group is tested only if it has at least 3 women and 3 men.
- **5% threshold.** The EU Pay Transparency Directive requires a joint pay assessment when a category of workers shows an
  unexplained gap of 5% or more. This project uses the same line.
- **Tenure.** The file has no hire dates. Longevity pay starts at 16-17 years of service, so a non-zero longevity payment
  marks long service. It is the only tenure control available.
- **Ranges.** Calendar-2025 base salaries are compared with the FY26 schedules in force from July 13, 2025. Step plans
  (police, fire, corrections, deputy sheriffs) are treated as running from the first step to the top step before longevity.
- **UK arms of US companies.** 47 employers are matched to US parents by reported name, using the patterns in
  `src/payequity/data.py` (for example, `^GOOGLE UK` for Alphabet). Where a parent has several UK entities, the largest
  reporting entity is used.
- **UK sectors.** The first SIC code is mapped to a sector; code 1 marks public-sector bodies.
