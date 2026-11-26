"""Build the formula-driven Excel pay-equity adjustment model.

Typed in: 2025 employee pay (public data), FY26 grade ranges (published schedules), and two statistics per comparator group
that need a regression (the unexplained gap after long service and its p-value). Everything else is an Excel formula:
part-time flags, range position, below-minimum flags, group medians and gaps, the action for each group, every employee's
pay lift, the budget and the checks. Change an input on the Inputs sheet and the whole model recalculates.
"""
from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from payequity import data as d  # noqa: E402
from payequity import metrics as m  # noqa: E402

OUT = ROOT / "excel" / "Pay_Equity_Adjustment_Model.xlsx"
INK, LIME, GREY = "111111", "D4F25A", "F2F3F5"
FONT = "Arial"
BLUE = Font(name=FONT, size=10, color="0000FF")
BLACK = Font(name=FONT, size=10, color="000000")
GREEN = Font(name=FONT, size=10, color="008000")
BOLD = Font(name=FONT, size=10, bold=True)
HEAD = Font(name=FONT, size=10, bold=True, color="FFFFFF")
TITLE = Font(name=FONT, size=16, bold=True, color=INK)
SUB = Font(name=FONT, size=10, italic=True, color="555555")
KPI = Font(name=FONT, size=18, bold=True, color=INK)
HEAD_FILL = PatternFill("solid", fgColor=INK)
INPUT_FILL = PatternFill("solid", fgColor="FFFF00")
LIME_FILL = PatternFill("solid", fgColor=LIME)
LIGHT = PatternFill("solid", fgColor=GREY)
THIN = Side(style="thin", color="D0D4DA")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
USD = '$#,##0;($#,##0);"-"'
PCT1 = '0.0%;-0.0%;"-"'
PCT2 = '0.00%;-0.00%;"-"'
RATIO = '0.00;-0.00;"-"'
INT = '#,##0;-#,##0;"-"'
P3 = '0.000'


def header(ws, row: int, labels: list[str], widths: list[int] | None = None) -> None:
    for i, lab in enumerate(labels, 1):
        c = ws.cell(row, i, lab)
        c.font, c.fill, c.alignment, c.border = HEAD, HEAD_FILL, Alignment(wrap_text=True, vertical="center"), BOX
    ws.row_dimensions[row].height = 32
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def put(ws, ref: str, value, font=BLACK, fmt=None, fill=None, comment: str | None = None):
    c = ws[ref]
    c.value = value
    c.font = font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if comment:
        c.comment = Comment(comment, "Model")
    return c


def build() -> Path:
    wb = Workbook()
    emp = m.employee_view(d.LATEST).sort_values(["department", "grade", "gender", "base_salary"]).reset_index(drop=True)
    grade_med = d.payroll()
    grade_med = grade_med[grade_med.year == d.LATEST].groupby("grade").base_salary.median()
    cg = m.comparator_groups(d.LATEST)
    rng = d.ranges().sort_values(["plan", "minimum"]).reset_index(drop=True)
    deps = m.departments(d.LATEST).sort_values("employees", ascending=False)
    h = m.headline(d.LATEST)
    n = len(emp)
    last = n + 1
    E = lambda col: f"Employees!${col}$2:${col}${last}"  # noqa: E731

    # ------------------------------------------------------------------ Cover
    ws = wb.active
    ws.title = "Cover"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 100
    put(ws, "B2", "Pay Equity Adjustment Model", TITLE)
    put(ws, "B3", f"Montgomery County, MD: {n:,} employees, calendar 2025 pay against the FY26 salary schedules", SUB)
    rows = [
        ("What it answers", "Are men and women in the same department and grade paid fairly? Which groups breach the 5% line? Who is paid below "
                            "the published range? What does it cost to fix, and does it fit the budget?"),
        ("How to use it", "Change the yellow cells on Inputs (threshold, which actions to fund, cap at grade maximum, budget). Every flag, "
                          "lift and total recalculates. Summary shows the result; Checks ties the model to the Python analysis."),
        ("Inputs", "Assumptions and switches"), ("Summary", "KPIs, budget, cost by department"),
        ("Groups", "165 comparator groups (same department and grade, 3+ women and 3+ men): medians, gap, action, cost"),
        ("Employees", f"{n:,} employees: range position, flags and the pay lift for each person"),
        ("Departments", "Employees, women share, groups to adjust, below-minimum count and cost for each department"),
        ("Ranges", "FY26 minimum, midpoint and maximum for 97 grades, with counts below, at and above the range"),
        ("Checks", "Model totals against the Python metrics layer: PASS / REVIEW"),
        ("Colour code", "Blue = typed data or input; black = formula; green = link to another sheet; yellow fill = input you can change"),
        ("Sources", "Montgomery County open data portal (Employee Salaries 2025); Montgomery County OHR FY26 salary schedules. "
                    "Unexplained gaps and p-values come from a regression in src/payequity/metrics.py (log pay on gender and long service, "
                    "robust standard errors)."),
    ]
    for i, (k, v) in enumerate(rows, 5):
        put(ws, f"B{i}", k, BOLD)
        c = put(ws, f"C{i}", v)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 30 if len(v) > 95 else 16

    # ------------------------------------------------------------------ Inputs
    ws = wb.create_sheet("Inputs")
    ws.sheet_view.showGridLines = False
    for col, w in zip("BCD", (44, 16, 90)):
        ws.column_dimensions[col].width = w
    put(ws, "B2", "Inputs", TITLE)
    put(ws, "B3", "Yellow cells can be changed. Everything else in the workbook follows from them.", SUB)
    header_row = 5
    for i, lab in enumerate(["Assumption", "Value", "Why"], 2):
        c = ws.cell(header_row, i, lab)
        c.font, c.fill = HEAD, HEAD_FILL
    inputs = [
        ("Gap threshold", d.EU_THRESHOLD / 100, PCT1, "EU Pay Transparency Directive: an unexplained 5%+ gap in a worker category triggers a joint pay assessment"),
        ("Minimum women and men per group", d.MIN_GROUP, INT, "Smaller groups are not reported"),
        ("Part-time cut-off (share of grade minimum)", d.PART_TIME_RATIO, PCT1, "Base pay under this share of the grade minimum is treated as part-time pay"),
        ("Significance level for 'Adjust'", 0.05, RATIO, "An unexplained gap must also be statistically clear to be adjusted"),
        ("Fund 'Adjust' groups?", "Yes", None, "Raise each full-time woman in the group by the unexplained gap"),
        ("Fund 'Justify' groups too?", "No", None, "Yes = also lift groups whose unexplained gap is 5%+ but not statistically clear"),
        ("Raise employees below range minimum?", "Yes", None, "Brings every full-time employee up to the published grade minimum"),
        ("Cap lifts at the grade maximum?", "Yes", None, "Yes = nobody is lifted above the published maximum"),
        ("Adjustment budget", 1_000_000, USD, "Annual budget available for equity adjustments"),
    ]
    yn = DataValidation(type="list", formula1='"Yes,No"', allow_blank=False)
    ws.add_data_validation(yn)
    for i, (lab, val, fmt, why) in enumerate(inputs, header_row + 1):
        put(ws, f"B{i}", lab, BOLD)
        c = put(ws, f"C{i}", val, BLUE, fmt, INPUT_FILL)
        c.border = BOX
        if val in ("Yes", "No"):
            yn.add(c)
        put(ws, f"D{i}", why, SUB)
    THR, MING, PTR, ALPHA, FUND_ADJ, FUND_JUS, FUND_MIN, CAP, BUDGET = (f"Inputs!$C${header_row + 1 + k}" for k in range(9))

    # ------------------------------------------------------------------ Ranges
    wr = wb.create_sheet("Ranges")
    header(wr, 1, ["Pay plan", "Grade", "Minimum", "Midpoint", "Maximum", "Range spread", "Range type", "Employees", "Full-time",
                   "Below minimum", "At maximum", "Above maximum", "At max share", "Mean compa-ratio"],
           [30, 8, 11, 11, 11, 10, 9, 10, 10, 10, 10, 10, 10, 11])
    for i, r in enumerate(rng.itertuples(), 2):
        wr.cell(i, 1, r.plan).font = BLUE
        wr.cell(i, 2, r.grade).font = BLUE
        for j, v in ((3, r.minimum), (4, r.midpoint), (5, r.maximum)):
            c = wr.cell(i, j, int(v))
            c.font, c.number_format = BLUE, USD
        put(wr, f"F{i}", f"=E{i}/C{i}-1", fmt=PCT1)
        wr.cell(i, 7, r.range_type).font = BLUE
        put(wr, f"H{i}", f'=COUNTIF({E("E")},B{i})', GREEN, INT)
        put(wr, f"I{i}", f'=COUNTIFS({E("E")},B{i},{E("S")},1)', GREEN, INT)
        put(wr, f"J{i}", f'=COUNTIFS({E("E")},B{i},{E("V")},1)', GREEN, INT)
        put(wr, f"K{i}", f'=COUNTIFS({E("E")},B{i},{E("X")},1,{E("S")},1)', GREEN, INT)
        put(wr, f"L{i}", f'=COUNTIFS({E("E")},B{i},{E("W")},1)', GREEN, INT)
        put(wr, f"M{i}", f'=IF(I{i}=0,"",K{i}/I{i})', fmt=PCT1)
        put(wr, f"N{i}", f'=IFERROR(AVERAGEIFS({E("T")},{E("E")},B{i},{E("S")},1),"")', GREEN, RATIO)
    rlast = len(rng) + 1
    wr.freeze_panes = "C2"

    # ------------------------------------------------------------------ Groups
    wg = wb.create_sheet("Groups")
    header(wg, 1, ["Comparator group", "Dept", "Department", "Grade", "Pay family", "Women (FT)", "Men (FT)", "Median women", "Median men",
                   "Raw gap", "Unexplained gap (after long service)", "p-value", "5%+ flag", "Action", "Women lifted", "Cost",
                   "Median women after lifts", "Raw gap after lifts"],
           [16, 7, 34, 7, 26, 9, 9, 12, 12, 9, 13, 8, 8, 10, 9, 12, 12, 10])
    for i, r in enumerate(cg.itertuples(), 2):
        for j, v in enumerate([r.comparator, r.department, r.department_name, r.grade, r.family], 1):
            wg.cell(i, j, v).font = BLUE
        put(wg, f"F{i}", f'=COUNTIFS({E("Y")},A{i},{E("H")},1,{E("S")},1)', GREEN, INT)
        put(wg, f"G{i}", f'=COUNTIFS({E("Y")},A{i},{E("H")},0,{E("S")},1)', GREEN, INT)
        for col, sex in (("H", 1), ("I", 0)):
            ref = f"{col}{i}"
            wg[ref] = ArrayFormula(ref, f'=MEDIAN(IF(({E("Y")}=A{i})*({E("H")}={sex})*({E("S")}=1),{E("I")}))')
            wg[ref].font, wg[ref].number_format = GREEN, USD
        put(wg, f"J{i}", f"=IF(I{i}=0,\"\",(I{i}-H{i})/I{i})", fmt=PCT1)
        put(wg, f"K{i}", float(r.unexplained_gap) / 100, BLUE, PCT1)
        put(wg, f"L{i}", float(r.unexplained_p), BLUE, P3)
        put(wg, f"M{i}", f"=IF(AND(F{i}>={MING},G{i}>={MING},J{i}>={THR}),1,0)", fmt=INT)
        put(wg, f"N{i}", f'=IF(M{i}=0,"None",IF(AND(K{i}>={THR},L{i}<{ALPHA}),"Adjust",IF(K{i}>={THR},"Justify","Explained")))')
        put(wg, f"O{i}", f'=COUNTIFS({E("Y")},A{i},{E("AB")},">0")', GREEN, INT)
        put(wg, f"P{i}", f'=SUMIFS({E("AB")},{E("Y")},A{i})', GREEN, USD)
        ref = f"Q{i}"
        wg[ref] = ArrayFormula(ref, f'=MEDIAN(IF(({E("Y")}=A{i})*({E("H")}=1)*({E("S")}=1),{E("AE")}))')
        wg[ref].font, wg[ref].number_format = GREEN, USD
        put(wg, f"R{i}", f"=IF(I{i}=0,\"\",(I{i}-Q{i})/I{i})", fmt=PCT1)
    glast = len(cg) + 1
    wg["K1"].comment = Comment("From a regression of log base pay on gender and long service within the group (src/payequity/metrics.py). "
                               "Converted to a gap: 1 - exp(coefficient).", "Model")
    wg.freeze_panes = "B2"
    wg.auto_filter.ref = f"A1:R{glast}"
    for txt, color in (("Adjust", LIME), ("Justify", "FFE08A"), ("Explained", "E4E7EB")):
        wg.conditional_formatting.add(f"N2:N{glast}", CellIsRule(operator="equal", formula=[f'"{txt}"'], fill=PatternFill("solid", fgColor=color)))
    G = lambda col: f"Groups!${col}$2:${col}${glast}"  # noqa: E731

    # ------------------------------------------------------------------ Employees
    we = wb.create_sheet("Employees")
    cols = ["Employee key", "Dept", "Department", "Division", "Grade", "Pay family", "Gender", "Female", "Base salary", "Overtime pay",
            "Longevity pay", "Total pay", "Long service", "Range min", "Range mid", "Range max", "Part-time flag (grades without a range)",
            "Likely part-time", "Full-time", "Compa-ratio", "Range position", "Below min", "Above max", "At max", "Comparator group",
            "Group action", "Unexplained gap", "Gap lift", "Min lift", "Total lift", "New base salary"]
    header(we, 1, cols, [12, 6, 30, 30, 6, 24, 6, 6, 11, 10, 10, 11, 6, 10, 10, 10, 10, 7, 7, 8, 8, 6, 6, 6, 14, 10, 9, 10, 10, 10, 11])
    R = f"Ranges!$B$2:$B${rlast}"
    for i, r in enumerate(emp.itertuples(), 2):
        vals = [r.employee_key, r.department, r.department_name, r.division, r.grade, r.family, r.gender]
        for j, v in enumerate(vals, 1):
            we.cell(i, j, v).font = BLUE
        we[f"H{i}"] = f'=IF(G{i}="F",1,0)'
        for col, v in (("I", r.base_salary), ("J", r.overtime_pay), ("K", r.longevity_pay)):
            c = we[f"{col}{i}"]
            c.value, c.font, c.number_format = round(float(v), 2), BLUE, USD
        we[f"L{i}"] = f"=I{i}+J{i}+K{i}"
        we[f"M{i}"] = f"=IF(K{i}>0,1,0)"
        for col, src in (("N", "C"), ("O", "D"), ("P", "E")):
            we[f"{col}{i}"] = f'=IFERROR(INDEX(Ranges!${src}$2:${src}${rlast},MATCH(E{i},{R},0)),"")'
        no_range_pt = int(r.base_salary < 0.70 * grade_med.get(r.grade, r.base_salary)) if not r.has_range else ""
        we[f"Q{i}"] = no_range_pt
        we[f"Q{i}"].font = BLUE
        we[f"R{i}"] = f'=IF(N{i}="",Q{i},IF(I{i}<{PTR}*N{i},1,0))'
        we[f"S{i}"] = f"=1-R{i}"
        we[f"T{i}"] = f'=IF(N{i}="","",I{i}/O{i})'
        we[f"U{i}"] = f'=IF(N{i}="","",(I{i}-N{i})/(P{i}-N{i}))'
        we[f"V{i}"] = f'=IF(N{i}="",0,IF(AND(S{i}=1,I{i}<N{i}-0.5),1,0))'
        we[f"W{i}"] = f'=IF(N{i}="",0,IF(I{i}>P{i}+0.5,1,0))'
        we[f"X{i}"] = f'=IF(N{i}="",0,IF(ABS(I{i}-P{i})<=0.5,1,0))'
        we[f"Y{i}"] = f'=B{i}&" | "&E{i}'
        we[f"Z{i}"] = f'=IFERROR(INDEX({G("N")},MATCH(Y{i},{G("A")},0)),"None")'
        we[f"AA{i}"] = f'=IFERROR(INDEX({G("K")},MATCH(Y{i},{G("A")},0)),0)'
        we[f"AB{i}"] = (f'=IF(AND(H{i}=1,S{i}=1,OR(AND(Z{i}="Adjust",{FUND_ADJ}="Yes"),AND(Z{i}="Justify",{FUND_JUS}="Yes"))),'
                        f'MAX(0,IF(AND({CAP}="Yes",P{i}<>""),MIN(I{i}/(1-AA{i}),P{i}),I{i}/(1-AA{i}))-I{i}),0)')
        we[f"AC{i}"] = f'=IF(AND(V{i}=1,{FUND_MIN}="Yes"),N{i}-I{i},0)'
        we[f"AD{i}"] = f"=AB{i}+AC{i}"
        we[f"AE{i}"] = f"=I{i}+AD{i}"
        for col in ("L", "N", "O", "P", "AB", "AC", "AD", "AE"):
            we[f"{col}{i}"].number_format = USD
        for col in ("T", "U"):
            we[f"{col}{i}"].number_format = RATIO
        we[f"AA{i}"].number_format = PCT1
        for col in ("N", "O", "P", "Z", "AA"):
            we[f"{col}{i}"].font = GREEN
    we.freeze_panes = "C2"
    we.auto_filter.ref = f"A1:AE{last}"

    # ------------------------------------------------------------------ Summary
    wsu = wb.create_sheet("Summary", 1)
    wsu.sheet_view.showGridLines = False
    for col, w in zip("BCDEF", (40, 14, 4, 40, 14)):
        wsu.column_dimensions[col].width = w
    put(wsu, "B2", "Summary", TITLE)
    put(wsu, "B3", "Calendar 2025 pay, FY26 ranges. All figures are formulas on the Employees and Groups sheets.", SUB)
    k = [
        ("Employees", f'=COUNTA({E("A")})', INT), ("Women share", f'=SUM({E("H")})/COUNTA({E("A")})', PCT1),
        ("Likely part-time", f'=SUM({E("R")})', INT), ("Full-time", f'=SUM({E("S")})', INT),
        ("Median base, full-time men", None, USD), ("Median base, full-time women", None, USD),
        ("Raw median gap, full-time", "=(C9-C10)/C9", PCT1), ("Adjusted gap (regression, Python)", round(h["adjusted_gap"] / 100, 5), PCT2),
        ("Groups tested", f'=COUNTIFS({G("F")},">="&{MING},{G("G")},">="&{MING})', INT), ("Groups at or over the threshold", f'=SUM({G("M")})', INT),
        ("  of which Adjust", f'=COUNTIF({G("N")},"Adjust")', INT), ("  of which Justify", f'=COUNTIF({G("N")},"Justify")', INT),
        ("  of which Explained", f'=COUNTIF({G("N")},"Explained")', INT),
        ("Full-time employees below range minimum", f'=SUM({E("V")})', INT), ("Above range maximum", f'=SUM({E("W")})', INT),
        ("Full-time employees at range maximum", f'=SUMPRODUCT({E("X")},{E("S")})', INT),
    ]
    put(wsu, "B4", "Workforce and gap", BOLD)
    for i, (lab, f, fmt) in enumerate(k, 5):
        put(wsu, f"B{i}", lab)
        if f is not None:
            put(wsu, f"C{i}", f, BLUE if isinstance(f, float) else BLACK, fmt)
    wsu["C9"] = ArrayFormula("C9", f'=MEDIAN(IF(({E("H")}=0)*({E("S")}=1),{E("I")}))')
    wsu["C10"] = ArrayFormula("C10", f'=MEDIAN(IF(({E("H")}=1)*({E("S")}=1),{E("I")}))')
    for ref in ("C9", "C10"):
        wsu[ref].number_format = USD
    wsu["C12"].comment = Comment("Regression of log base pay on gender with grade, department and long-service controls, full-time staff, "
                                 "src/payequity/metrics.py. Typed in because Excel has no regression with 70+ dummy variables.", "Model")
    put(wsu, "E4", "Adjustment budget", BOLD)
    b = [("Cost: gap adjustments", f'=SUM({E("AB")})', USD), ("Cost: raise to range minimum", f'=SUM({E("AC")})', USD),
         ("Total cost", "=F6+F7", USD), ("Employees receiving a lift", f'=COUNTIF({E("AD")},">0")', INT),
         ("Share of base payroll", f'=F8/SUM({E("I")})', PCT2), ("Budget", f"={BUDGET}", USD), ("Budget left (shortfall)", "=F11-F8", USD),
         ("Fits the budget?", '=IF(F8<=F11,"Yes","No")', None),
         ("Average raw gap, Adjust groups: before", None, PCT1), ("Average raw gap, Adjust groups: after lifts", None, PCT1)]
    for i, (lab, f, fmt) in enumerate(b, 6):
        put(wsu, f"E{i}", lab)
        if f is not None:
            put(wsu, f"F{i}", f, GREEN if "Inputs!" in f else BLACK, fmt)
    put(wsu, "F14", f'=IFERROR(AVERAGEIFS({G("J")},{G("N")},"Adjust"),0)', GREEN)
    put(wsu, "F15", f'=IFERROR(AVERAGEIFS({G("R")},{G("N")},"Adjust"),0)', GREEN)
    for ref in ("F14", "F15"):
        wsu[ref].number_format = PCT1
    wsu.conditional_formatting.add("F13", CellIsRule(operator="equal", formula=['"Yes"'], fill=LIME_FILL))
    wsu.conditional_formatting.add("F13", CellIsRule(operator="equal", formula=['"No"'], fill=PatternFill("solid", fgColor="F4B6B6")))
    # ------------------------------------------------------------------ Departments (sheet) + chart on Summary
    wd = wb.create_sheet("Departments", 2)
    header(wd, 1, ["Department", "Code", "Employees", "Full-time", "Women share", "Groups to adjust", "Below minimum", "Adjustment cost"],
           [40, 7, 11, 11, 11, 11, 11, 14])
    rq0 = m.remediation(d.LATEST)
    dcost = rq0.groupby("department")["cost"].sum()
    deps = deps.assign(_c=deps.department.map(dcost).fillna(0)).sort_values(["_c", "employees"], ascending=False)
    short = lambda s: s.replace("Department of ", "").replace("Office of ", "").replace("Offices of the ", "")  # noqa: E731
    for i, r in enumerate(deps.itertuples(), 2):
        wd.cell(i, 1, short(r.department_name)).font = BLUE
        wd.cell(i, 2, r.department).font = BLUE
        put(wd, f"C{i}", f'=COUNTIF({E("B")},B{i})', GREEN, INT)
        put(wd, f"D{i}", f'=SUMIFS({E("S")},{E("B")},B{i})', GREEN, INT)
        put(wd, f"E{i}", f'=IF(C{i}=0,"",COUNTIFS({E("B")},B{i},{E("H")},1)/C{i})', GREEN, PCT1)
        put(wd, f"F{i}", f'=COUNTIFS({G("B")},B{i},{G("N")},"Adjust")', GREEN, INT)
        put(wd, f"G{i}", f'=SUMIFS({E("V")},{E("B")},B{i})', GREEN, INT)
        put(wd, f"H{i}", f'=SUMIFS({E("AD")},{E("B")},B{i})', GREEN, USD)
    dlast = len(deps) + 1
    put(wd, f"A{dlast + 1}", "Total", BOLD)
    for col, fmt in (("C", INT), ("D", INT), ("F", INT), ("G", INT), ("H", USD)):
        c = put(wd, f"{col}{dlast + 1}", f"=SUM({col}2:{col}{dlast})", BOLD, fmt)
        c.border = Border(top=Side(style="thin", color=INK))
    wd.freeze_panes = "B2"
    wd.conditional_formatting.add(f"H2:H{dlast}", FormulaRule(formula=["H2>0"], fill=LIME_FILL))
    ntop = int((deps._c > 0).sum())
    ch = BarChart()
    ch.type = "bar"
    ch.title = "Adjustment cost by department"
    ch.style = 2
    ch.height, ch.width = 11, 17
    ch.add_data(Reference(wd, min_col=8, min_row=1, max_row=1 + ntop), titles_from_data=True)
    ch.set_categories(Reference(wd, min_col=1, min_row=2, max_row=1 + ntop))
    ch.legend = None
    ch.series[0].graphicalProperties.solidFill = INK
    ch.series[0].graphicalProperties.line.solidFill = INK
    ch.y_axis.majorGridlines = None
    ch.y_axis.numFmt = '$#,##0'
    ch.x_axis.scaling.orientation = "maxMin"
    ch.gapWidth = 60
    wsu.add_chart(ch, "B24")
    put(wsu, "B22", "Where the money goes (formulas on the Departments sheet)", BOLD)

    # ------------------------------------------------------------------ Checks
    wc = wb.create_sheet("Checks")
    header(wc, 1, ["Check", "Model", "Python", "Difference", "Status"], [52, 16, 16, 12, 10])
    rq = m.remediation(d.LATEST)
    checks = [
        ("Employees", "=Summary!C5", h["employees"], INT), ("Likely part-time", "=Summary!C7", h["part_time"], INT),
        ("Full-time", "=Summary!C8", h["full_time"], INT), ("Median base, full-time men", "=Summary!C9", h["median_men_ft"], USD),
        ("Median base, full-time women", "=Summary!C10", h["median_women_ft"], USD),
        ("Raw median gap, full-time", "=Summary!C11", h["raw_gap_ft"] / 100, PCT2), ("Groups tested", "=Summary!C13", h["groups_tested"], INT),
        ("Groups at or over 5%", "=Summary!C14", h["groups_flagged"], INT), ("Groups to adjust", "=Summary!C15", h["groups_adjust"], INT),
        ("Groups to justify", "=Summary!C16", h["groups_justify"], INT), ("Below range minimum", "=Summary!C18", h["below_min"], INT),
        ("Above range maximum", "=Summary!C19", h["above_max"], INT),
        ("Cost: gap adjustments", "=Summary!F6", float(rq.loc[rq.kind == "Pay-gap group", "cost"].sum()), USD),
        ("Cost: raise to minimum", "=Summary!F7", float(rq.loc[rq.kind == "Below range minimum", "cost"].sum()), USD),
        ("Total cost", "=Summary!F8", h["remediation_cost"], USD),
        ("Employees receiving a lift (each person once)", "=Summary!F9", h["remediation_people_unique"], INT),
    ]
    for i, (lab, f, py, fmt) in enumerate(checks, 2):
        wc.cell(i, 1, lab)
        put(wc, f"B{i}", f, GREEN, fmt)
        put(wc, f"C{i}", round(float(py), 6), BLUE, fmt)
        put(wc, f"D{i}", f"=B{i}-C{i}", fmt=fmt)
        put(wc, f"E{i}", f'=IF(ABS(D{i})<=MAX(0.0001,ABS(C{i})*0.000001),"PASS","REVIEW")')
    clast = len(checks) + 1
    put(wc, f"A{clast + 2}", "All checks", BOLD)
    put(wc, f"E{clast + 2}", f'=IF(COUNTIF(E2:E{clast},"PASS")={len(checks)},"PASS","REVIEW")', BOLD)
    wc.conditional_formatting.add(f"E2:E{clast + 2}", CellIsRule(operator="equal", formula=['"PASS"'], fill=LIME_FILL))
    wc.conditional_formatting.add(f"E2:E{clast + 2}", CellIsRule(operator="equal", formula=['"REVIEW"'], fill=PatternFill("solid", fgColor="F4B6B6")))
    put(wc, f"A{clast + 3}", "Checks are run with the default inputs. Changing an input changes the model on purpose, so REVIEW is expected then.", SUB)

    order = ["Cover", "Inputs", "Summary", "Departments", "Groups", "Employees", "Ranges", "Checks"]
    wb._sheets = [wb[n] for n in order]
    wb.active = 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    return OUT


if __name__ == "__main__":
    print(build())
