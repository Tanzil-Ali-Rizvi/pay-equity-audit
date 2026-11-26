# Pay Equity & Pay Transparency Audit

[![Live demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://tanzil-pay-equity.streamlit.app/)
[![CI](https://github.com/Tanzil-Ali-Rizvi/pay-equity-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/Tanzil-Ali-Rizvi/pay-equity-audit/actions/workflows/ci.yml)
![Excel](https://img.shields.io/badge/Excel-adjustment%20budget%20model-217346)
![Power BI](https://img.shields.io/badge/Power%20BI-9--page%20report-F2C811)
![Python](https://img.shields.io/badge/python-3.11%20|%203.12%20|%203.13-blue)
![Data](https://img.shields.io/badge/data-10%2C632%20real%20employees-111111)
![License](https://img.shields.io/badge/license-MIT-green)

**Are men and women in the same job paid the same? Who is paid outside the published pay range? What does it cost to
fix?** This is a full pay-equity audit of a real US employer: Montgomery County, Maryland, with 10,632 employees, 2025 pay
and the FY26 published salary ranges. It is done the way a compensation or HR analytics team would prepare for a
pay-transparency report, and it ends in a costed, approvable action list.

**Live demo:** [tanzil-pay-equity.streamlit.app](https://tanzil-pay-equity.streamlit.app/) · **Memo:** [docs/findings.md](docs/findings.md)

![App overview](docs/img/app_overview.png)

## What problem this solves

**The problem.** Pay transparency is now law. A growing list of US states, including California, New York, Colorado,
Washington and Illinois, require salary ranges on job postings. The EU Pay Transparency Directive makes employers with 150+
staff report their gender pay gaps from June 2027. Any unexplained gap of 5% or more in a category of workers triggers a
joint pay assessment. That covers US companies with staff in Europe. HR teams now have to answer four questions with
evidence, not opinion:

1. Is there a gender pay gap for the same work, once job level and tenure are accounted for?
2. Which specific job groups break the 5% line, and is each gap explainable?
3. Is everyone paid inside the range we publish?
4. What does it cost to fix, and does it fit the budget?

**What this project does about it.**

- **Builds the dataset** from public sources: the county's employee salary file, plus 12 salary-schedule PDFs parsed into
  97 grade ranges (minimum, midpoint and maximum).
- **Cleans it like an HR analyst would.** Prorated part-time pay is flagged, because it would distort the gap, and long
  service is identified from longevity pay.
- **Measures the gap three ways:**
  - raw, using the UK/EU reporting convention;
  - adjusted, with a regression on grade, department and long service and robust standard errors;
  - on total pay including overtime.
- **Tests 165 same-job groups** (same department and grade) and triages every group at 5%+ as **Adjust**, **Justify** or
  **Explained**.
- **Costs the fix:** raise women in Adjust groups by the unexplained gap, capped at the grade maximum, and bring everyone
  below the range minimum up to it.
- **Benchmarks against the market** using 11,205 UK gender pay gap filings, including the UK arms of 47 US companies.

**Who it is for:** compensation and benefits analysts, HR and people analytics teams, payroll analysts, total-rewards
leads, and HR business partners preparing pay-transparency or pay-equity reviews.

**Questions it answers**

| Question | Answer from the data |
| --- | --- |
| Is there a gender pay gap for the same work? | Small: 0.51% after grade, department and long service (95% CI 0.01% to 1.00%), well under the 5% line |
| Why does the raw number look different? | 536 likely part-timers (71% women) pull the all-staff gap to +1.4%; among full-time staff women's median is 2.2% *higher* |
| Where is the real gap? | Overtime. It is 11.1% of men's pay and 3.0% of women's, so the full-time total-pay gap is 5.1% |
| Which job groups need action? | 30 of 165 groups pay women 5%+ less: 5 Adjust, 7 Justify, 18 explained by long service |
| Which is the worst? | Police grade 15: women's median is 32% below men's; 12.1% is unexplained after long service (p < 0.001), and 15 of 33 women sit at the grade minimum vs 6 of 40 men |
| Is everyone paid inside the published range? | No: 112 full-time staff are below the minimum (60 of them in one HHS grade) and 28 are above the maximum; 42% sit at the maximum |
| What does fixing it cost? | $949,336 a year for 182 people, 0.09% of base payroll ($656,090 for gaps + $293,246 to reach the minimum) |
| How does that compare with the market? | The UK median employer gap is 8.0%; the UK arms of 47 US companies sit at 14.1%, and 68% of them are at 5%+ |

## The answer in 30 seconds

| Finding | Evidence |
| --- | --- |
| **Equitable on base pay, like for like** | Adjusted gap 0.51%; raw → grade → department → long service moves it -1.7% → 1.9% → 0.4% → 0.5% |
| **The problems are local and fixable** | 5 Adjust groups (Police 15 and 20, Libraries 24, Recreation M3, Animal Services 20), cost $656,090 |
| **Range compliance matters as much** | 112 below-minimum staff cost $293,246 to fix; 3,894 people topped out at the maximum |
| **Overtime is structural** | $93.8M of overtime; 60% goes to the top 10% of earners in Fire, Police, Transportation and Corrections |

**Recommendation:** approve the 5 Adjust groups and the below-minimum fix this cycle ($949k). Document a gender-neutral
reason for the 7 Justify groups, and review how overtime is offered. Full memo: [docs/findings.md](docs/findings.md).

## For analyst reviewers: the HR, comp and BI work

- **Compensation analytics:**
  - compa-ratio (base pay ÷ range midpoint) and range position;
  - below-minimum, at-maximum and above-maximum counts;
  - within-grade compa-ratio by gender (women lower in 28 of 61 grades, p = 0.045).
- **Pay-equity statistics:**
  - UK/EU gap convention;
  - OLS on log pay with HC1 robust standard errors, built in numpy;
  - a step-by-step decomposition;
  - Mann-Whitney tests per group;
  - a per-group regression controlling for long service.
- **Data engineering from PDFs:** [`scripts/parse_schedules.py`](scripts/parse_schedules.py) parses 12 two-column salary
  schedules (range plans and step plans) into one grade table.
- **Definitions in writing:** [data/README.md](data/README.md) gives the source and rule behind every flag.

### Excel adjustment budget model

[`excel/Pay_Equity_Adjustment_Model.xlsx`](excel/) is a live model of the whole audit:

- **Eight sheets:** Cover, Inputs, Summary, Departments, Groups, Employees, Ranges and Checks.
- **215,000 live formulas** on 10,632 employee rows, and no hard-coded results:
  - part-time flags and range position;
  - group medians and gaps;
  - each group's action;
  - every person's pay lift;
  - the budget.
- **Inputs you can change** (yellow cells): the gap threshold, which actions to fund, the cap at grade maximum, and the
  budget. The flags, lifts and totals all recalculate.
- **Colour-coded:** blue cells are typed data, black are formulas, green are cross-sheet links.
- **Self-checks:** all 16 checks against the Python analysis pass.

![Excel summary](docs/img/excel_summary.png)

### Power BI report

A nine-page report in the same monochrome look as the app: grey canvas, white cards, ink type, a lime accent and red only
for problems.

- **Pages:** Executive Overview, Governance & QA, Job Groups, Pay Ranges, Overtime & Total Pay, Market Benchmark, Cohort
  Analysis, How This Dashboard Works and Model Guide.
- **Model as code.** [`powerbi/build_pbip.py`](powerbi/build_pbip.py) generates the whole Power BI project: the TMDL model
  with Power Query source → staging → fact, 73 DAX measures in numbered folders, and nine PBIR pages.
- **Business logic in DAX.** Group tests, the Adjust/Justify/Explained action and the capped adjustment cost are all
  measures, so every slicer recalculates them.
- **Reconciled.** The Governance & QA page checks 21 headline figures, DAX against Python. **All 21 pass.**

The saved file is [`powerbi/Pay Equity Audit.pbix`](powerbi/), with the data frozen inside so it opens anywhere. A
[PDF export](powerbi/Pay%20Equity%20Audit.pdf) is next to it.

![Power BI executive overview](docs/img/pbi_01_overview.png)

| Governance & QA: 21 of 21 PASS | Job Groups |
|---|---|
| ![Governance](docs/img/pbi_02_governance.png) | ![Groups](docs/img/pbi_03_groups.png) |
| **Pay Ranges** | **Market Benchmark** |
| ![Ranges](docs/img/pbi_04_ranges.png) | ![Market](docs/img/pbi_06_market.png) |

### Streamlit app

Try it live: [tanzil-pay-equity.streamlit.app](https://tanzil-pay-equity.streamlit.app/). It has seven tabs:

- **Overview:** the hero numbers, the total-pay gap as a dot matrix, and the decomposition.
- **Needs you:** a review queue where you Approve or Decline each group against a budget slider, then download the
  decisions.
- **Departments:** a status pill for every department.
- **Pay ranges:** every employee plotted inside their range.
- **Trend & market:** 2019-2025 trends and the UK benchmark.
- **Ask the data:** the grounded assistant.
- **Method & files:** the method and downloads.

| Needs you: approve the fixes against a budget | Where people sit in their ranges |
| --- | --- |
| ![Needs you](docs/img/app_needs_you.png) | ![Ranges](docs/img/app_ranges.png) |

## For AI engineering reviewers: the grounded pay-equity assistant

Example questions: *"Is our pay fair?"*, *"What is going on in POL grade 15?"*, *"Does it fit an $800k budget?"*, *"How
does Goldman Sachs do in the UK?"*

- **Ten typed tools** with OpenAI function schemas over the governed metrics:
  - overview
  - department profile
  - group detail
  - review queue
  - remediation budget
  - gap drivers
  - pay ranges
  - trend
  - UK benchmark
  - rank departments
- **Entity resolution.** It recognises departments by code or name ("police", "HHS", "the library system"), comparator
  groups ("POL 15", "Recreation grade M3"), dollar budgets ("$500k", "$1 million") and US companies.
- **Two modes, same facts.** In offline mode, a deterministic planner chooses the tools. With an OpenAI-compatible model,
  the model chooses them through function calling.
- **Grounding check with fallback.** If an answer contains a number that the tools did not return, the assistant falls
  back to the template answer.

**Evaluation, gated in CI:**

| Check | Result | Gate |
| --- | --- | --- |
| Tool selection, build set | 42/42 | 95% |
| Tool selection, held-out set (never tuned on) | 14/15 | reported |
| Answers grounded in tool results (every department and flagged group included) | 129/129 | 100% |
| Tampered answers caught (every number altered) | 1,604/1,604 | 100% |
| Claims: adjusted gap and its CI under 5%; total-pay gap above base gap; fix under 0.1% of payroll | 0.51% (CI to 1.00%); 5.1% vs -2.2%; 0.087% | all three |

**Known limit, left visible.** One held-out question misses and is left unfixed so the score stays honest: *"We have $800k
set aside. Is that enough?"* goes to the overview instead of the budget tool, because "set aside" and "enough" are not
budget words for the planner. The details are in [evals/results.md](evals/results.md).

## Run it

```bash
git clone https://github.com/Tanzil-Ali-Rizvi/pay-equity-audit
cd pay-equity-audit
pip install -r requirements-dev.txt
streamlit run app/streamlit_app.py       # dashboard + assistant, offline
pytest -q && python evals/run_evals.py   # 12 tests, gated evals
python scripts/build_excel.py            # rebuild the Excel model (then recalculate in Excel or LibreOffice)
python scripts/export_powerbi.py         # raw tables + Python reference values for Power BI
python powerbi/build_pbip.py --data-dir "C:/path/to/powerbi/data/"   # generate the Power BI project
```

To use an LLM for the assistant, set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` (any OpenAI-compatible endpoint; see
`.env.example`).

## Project layout

```
data/raw/          county salaries 2019-2025, FY27 schedule PDFs, parsed FY26 ranges, UK filings 2017-2025
scripts/           schedule parser, Excel builder, Power BI export
src/payequity/     data.py (cleaning rules), metrics.py (gaps, regression, groups, costs), tools.py, agent.py, llm.py
app/               Streamlit app
excel/             adjustment budget model
powerbi/           PBIP generator, .pbix, PDF
evals/             build and held-out questions, gated eval runner, results
docs/              findings memo and screenshots
```

## Data and limits

The sources are the Montgomery County, MD open data portal (Employee Salaries, 2019-2025), Montgomery County OHR salary
schedules (FY26 half of the FY27 PDFs), and the UK Government Equalities Office gender pay gap service (2017-18 to 2025-26).

The public file has no job title below grade, no hire date, no hours worked and no performance rating. Part-time status is
inferred from pay below the range, and long service is the 16+ year longevity step, not tenure. A flag is a prompt to
review with HR and counsel, not proof of discrimination.

## License

MIT
