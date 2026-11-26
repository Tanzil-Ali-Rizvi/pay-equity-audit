"""Generate the Power BI project (PBIP: TMDL semantic model + PBIR report) for the Pay Equity Audit.

House format (power-bi-dashboard-format): source -> staging -> Employees fact with the business logic in Power Query, a governance label
and Needs Review flag, measures in numbered folders, a DAX vs Python reconciliation with PASS/REVIEW status, nine pages (Executive Overview,
Governance & QA, detail pages, Cohort Analysis, How This Dashboard Works, Model Guide), 1280 x 790 canvas with a header banner. The theme
follows the project's monochrome look: soft-grey page, white cards, ink type, lime accent, red only for problems. Run after
scripts/export_powerbi.py:

    python powerbi/build_pbip.py --data-dir "C:/Users/<you>/Downloads/pay_equity_powerbi/data/"

Open PayEquityAudit.pbip in Power BI Desktop, refresh, then save as .pbix.
"""
from __future__ import annotations

import argparse
import json
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "PayEquityAudit"
NAME = "PayEquityAudit"
TITLE = "Pay Equity Audit"
VC = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"
PG = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
INK, LIME, LIME_DK, RED, GREY = "#111111", "#D4F25A", "#9DBA1E", "#E5484D", "#A9AEB6"
MUTED, LINE, BG = "#6B7078", "#E3E5E9", "#E7E9EC"
W, H, M = 1280, 790, 15
M_ = "_Measures"


def tag(*parts) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "pay-equity-audit/" + "/".join(map(str, parts))))


def m_csv(file: str, columns: int) -> str:
    return (f'let\n    Source = Csv.Document(File.Contents(DataFolder & "{file}"), [Delimiter = ",", Columns = {columns}, Encoding = 65001, '
            'QuoteStyle = QuoteStyle.Csv]),\n    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),\n'
            '    Blanks = Table.TransformColumns(Promoted, {}, each if _ = "" then null else _)\nin\n    Blanks')


def m_rows(rows: list[tuple], cols: list[str]) -> str:
    def lit_(v):
        if v is None:
            return "null"
        if isinstance(v, (int, float)):
            return str(v)
        return '"' + str(v).replace('"', '""') + '"'
    body = ",\n        ".join("{" + ", ".join(lit_(x) for x in r) + "}" for r in rows)
    return f"let\n    Source = Table.FromRows({{\n        {body}\n    }}, {{{', '.join(chr(34) + c + chr(34) for c in cols)}}})\nin\n    Source"


def tmdl_expr(text: str, indent: int) -> str:
    pad = "\t" * indent
    return "\n".join(pad + line for line in text.split("\n"))


def column(name: str, dtype: str, fmt: str | None = None, hidden: bool = False, sort_by: str | None = None, table: str = "") -> str:
    lines = [f"\tcolumn {quote(name)}", f"\t\tdataType: {dtype}"]
    if fmt:
        lines.append(f"\t\tformatString: {fmt}")
    if hidden:
        lines.append("\t\tisHidden")
    if sort_by:
        lines.append(f"\t\tsortByColumn: {quote(sort_by)}")
    lines += [f"\t\tlineageTag: {tag(table, 'col', name)}", f"\t\tsummarizeBy: {'none' if dtype in ('string', 'boolean') or name.endswith(('year', 'order')) else 'sum'}",
              f"\t\tsourceColumn: {name}", ""]
    return "\n".join(lines)


def quote(n: str) -> str:
    return n if n.replace("_", "").isalnum() else "'" + n.replace("'", "''") + "'"


def table_tmdl(name: str, cols: list[tuple], m: str, hidden: bool = False, extra: str = "") -> str:
    head = [f"table {quote(name)}", f"\tlineageTag: {tag(name)}"]
    if hidden:
        head.append("\tisHidden")
    body = "\n".join(head) + "\n\n" + extra + "".join(column(*c, table=name) if isinstance(c, tuple) else c for c in cols)
    part = f"\tpartition {quote(name)} = m\n\t\tmode: import\n\t\tsource =\n{tmdl_expr(m, 4)}\n\n\tannotation PBI_ResultType = Table\n"
    return body + part


def measures_tmdl() -> str:
    lines = [f"table {M_}", f"\tlineageTag: {tag(M_)}", ""]
    for name, folder, fmt, expr, hidden in measures():
        lines.append(f"\tmeasure {quote(name)} =")
        lines.append(tmdl_expr(expr, 3))
        if fmt:
            lines.append(f"\t\tformatString: {fmt}")
        if hidden:
            lines.append("\t\tisHidden")
        lines += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag(M_, name)}", ""]
    lines += ["\tcolumn Placeholder", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {tag(M_, 'placeholder')}", "\t\tsummarizeBy: none",
              "\t\tsourceColumn: Placeholder", "",
              f"\tpartition {M_} = m", "\t\tmode: import", "\t\tsource =",
              tmdl_expr('let\n    Source = Table.FromRows({}, type table [Placeholder = text])\nin\n    Source', 4), "",
              "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lines)

def lit(v):
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def legend(pos):
    return [{"properties": {"show": lit(True), "position": lit(pos)}}]


def color(c):
    return {"solid": {"color": lit(c)}}


def meas(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": M_}}, "Property": name}}


def col(table, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def proj(f, display=None):
    k = "Measure" if "Measure" in f else "Column"
    ent, prop = f[k]["Expression"]["SourceRef"]["Entity"], f[k]["Property"]
    p = {"field": f, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        p["displayName"] = display
    return p


class Page:
    def __init__(self, name, display, subtitle, prefix):
        self.name, self.display, self.prefix, self.visuals, self.z = name, display, prefix, [], 0
        self.text(f"{TITLE}  |  {display} - {subtitle}", M, 8, W - 2 * M, 46, size=15, bold=True, fg="#FFFFFF", bg=INK, border=False, name="header",
                  radius=18)

    def add(self, vtype, x, y, w, h, roles=None, title=None, objects=None, sort=None, container=None, name=None, filters=None):
        self.z += 1
        v = {"visualType": vtype, "objects": objects or {}, "drillFilterOtherVisuals": True}
        if roles:
            v["query"] = {"queryState": {r: {"projections": ps} for r, ps in roles.items()}}
            if sort:
                f, d = sort
                v["query"]["sortDefinition"] = {"sort": [{"field": f, "direction": d}], "isDefaultSort": True}
        vco = container or {}
        vco.setdefault("subTitle", [{"properties": {"show": lit(False)}}])
        pad = 14 if vtype == "textbox" else 10  # consistent inner padding so text never touches the card edge
        vpad = 4 if vtype == "slicer" else pad - 2  # slicers need the height for the dropdown
        vco.setdefault("padding", [{"properties": {"top": lit(vpad), "bottom": lit(vpad), "left": lit(pad), "right": lit(pad)}}])
        if vtype == "areaChart":  # light shading under each line, as in the reference dashboards
            v["objects"].setdefault("dataPoint", []).append({"properties": {"transparency": lit(85)}})
        if vtype == "tableEx":
            v["objects"].setdefault("total", [{"properties": {"totals": lit(False)}}])
        if vtype == "slicer":
            v["objects"].setdefault("header", [{"properties": {"show": lit(False)}}])
            v["objects"].setdefault("data", [{"properties": {"mode": lit("Dropdown")}}])
        if title is not None:
            vco.setdefault("title", [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(INK), "fontSize": lit(11), "bold": lit(True)}}])
        if vco:
            v["visualContainerObjects"] = vco
        body = {"$schema": VC, "name": name or f"{self.prefix}_v{self.z:02d}",
                "position": {"x": x, "y": y, "z": self.z * 1000, "height": h, "width": w, "tabOrder": self.z * 1000}, "visual": v}
        if filters:
            body["filterConfig"] = {"filters": filters}
        self.visuals.append(body)

    def text(self, text, x, y, w, h, size=10, bold=False, fg=INK, bg="#FFFFFF", border=True, name=None, radius=18):
        paras = []
        for line in text.split("\n"):
            b = bold or line.startswith("**")
            line = line.replace("**", "")
            paras.append({"textRuns": [{"value": line or " ", "textStyle": {"fontSize": f"{size}pt", "color": fg, **({"fontWeight": "bold"} if b else {})}}]})
        cont = {"background": [{"properties": {"show": lit(True), "color": color(bg), "transparency": lit(0)}}],
                "border": [{"properties": {"show": lit(True), "color": color(LINE if border else bg), "radius": lit(radius)}}],
                "dropShadow": [{"properties": {"show": lit(border)}}]}
        if name == "header":  # banner: tight vertical padding so the 15pt title sits centred, wide left inset
            cont["padding"] = [{"properties": {"top": lit(4), "bottom": lit(2), "left": lit(20), "right": lit(20)}}]
        self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]}, container=cont, name=name and f"{self.prefix}_{name}")

    def card(self, measure, label, x, y, w, h, fg=INK, filled=False):
        cont = {"title": [{"properties": {"show": lit(False)}}]}
        if filled:  # highlighted card: lime fill with ink text, as in the reference video
            cont["background"] = [{"properties": {"show": lit(True), "color": color(LIME), "transparency": lit(0)}}]
            cont["border"] = [{"properties": {"show": lit(True), "color": color(LIME), "radius": lit(18)}}]
        self.add("card", x, y, w, h, {"Values": [proj(meas(measure), label)]}, container=cont,
                 objects={"labels": [{"properties": {"fontSize": lit(22), "color": color(INK if filled else fg), "bold": lit(False), "fontFamily": lit("Segoe UI Light")}}],
                          "categoryLabels": [{"properties": {"show": lit(True), "color": color(INK if filled else MUTED), "fontSize": lit(9)}}]})

    def kpis(self, items, y=64, h=86):
        n = len(items)
        w = (W - 2 * M - (n - 1) * 10) / n
        for i, (m, lab, *fg) in enumerate(items):
            self.card(m, lab, round(M + i * (w + 10)), y, round(w), h, *(fg or [INK]), filled=(i == 0))

    def write(self, root: Path):
        d = root / "pages" / self.name
        (d / "visuals").mkdir(parents=True, exist_ok=True)
        (d / "page.json").write_text(json.dumps({"$schema": PG, "name": self.name, "displayName": self.display, "displayOption": "FitToPage",
                                                 "height": H, "width": W}, indent=2))
        for v in self.visuals:
            vd = d / "visuals" / v["name"]
            vd.mkdir(exist_ok=True)
            (vd / "visual.json").write_text(json.dumps(v, indent=2))


def series_colors(names_colors, metadata_prefix=M_):
    return [{"properties": {"fill": color(c)}, "selector": {"metadata": f"{metadata_prefix}.{n}"}} for n, c in names_colors]


def line_styles(items):
    return [{"properties": {"strokeWidth": lit(w), "lineStyle": lit(s)}, "selector": {"metadata": f"{M_}.{n}"}} for n, w, s in items]


def table_fmt(widths=None, wrap=False):
    o = {"columnHeaders": [{"properties": {"fontColor": color(MUTED), "backColor": color("#F1F2F4"), "bold": lit(True), "wordWrap": lit(True)}}],
         "values": [{"properties": {"fontColor": color(INK), "backColorPrimary": color("#FFFFFF"), "backColorSecondary": color("#FFFFFF"), "wordWrap": lit(wrap)}}],
         "horizontalGrid": [{"properties": {"show": lit(True), "gridHorizontalColor": color(LINE)}}],
         "grid": [{"properties": {"rowPadding": lit(4)}}]}
    if widths:
        o["columnWidth"] = [{"properties": {"value": lit(wv)}, "selector": {"metadata": k}} for k, wv in widths.items()]
    return o



def topn_filter(field_col, measure_name, n):
    return None  # Top-N filters are applied through sort + visual size instead (kept simple for portability)



def text_filter(table: str, column: str, value: str, name: str) -> dict:
    return {"name": name, "field": col(table, column), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": column}}],
                                                       "Values": [[{"Literal": {"Value": "'" + value + "'"}}]]}}}]}}


def default_slicer(table: str, column: str, value: str) -> dict:
    return {"data": [{"properties": {"mode": lit("Dropdown")}}], "selection": [{"properties": {"singleSelect": lit(True)}}],
            "general": [{"properties": {"filter": {"filter": {
                "Version": 2, "From": [{"Name": "c", "Entity": table, "Type": 0}],
                "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": column}}],
                                                "Values": [[{"Literal": {"Value": "'" + value + "'"}}]]}}}]}}}}]}



# ================================================================== semantic model (TMDL)
EMP_COLS = ["employee_key", "department", "department_name", "division", "grade", "family", "gender", "base_salary", "overtime_pay", "longevity_pay"]

RANGES_STAGING = """let
    Source = Ranges_Source,
    Typed = Table.TransformColumnTypes(Source, {{"grade", type text}, {"plan", type text}, {"family", type text}, {"minimum", type number},
        {"midpoint", type number}, {"maximum", type number}, {"range_type", type text}}, "en-US")
in
    Typed"""

EMP_STAGING = """let
    Source = Employees_Source,
    Typed = Table.TransformColumnTypes(Source, {{"employee_key", type text}, {"department", type text}, {"department_name", type text},
        {"division", type text}, {"grade", type text}, {"family", type text}, {"gender", type text}, {"base_salary", type number},
        {"overtime_pay", type number}, {"longevity_pay", type number}}, "en-US"),
    Kept = Table.SelectRows(Typed, each [base_salary] <> null and [gender] <> null),
    Zeros = Table.ReplaceValue(Kept, null, 0, Replacer.ReplaceValue, {"overtime_pay", "longevity_pay"})
in
    Zeros"""

FACT = """let
    Source = Employees_Staging,
    R = Table.SelectColumns(Ranges_Staging, {"grade", "minimum", "midpoint", "maximum"}),
    Joined = Table.NestedJoin(Source, {"grade"}, R, {"grade"}, "r", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Joined, "r", {"minimum", "midpoint", "maximum"}),
    GradeMed = Table.Group(Source, {"grade"}, {{"grade_median", each List.Median([base_salary]), type number}}),
    J2 = Table.NestedJoin(Expanded, {"grade"}, GradeMed, {"grade"}, "g", JoinKind.LeftOuter),
    E2 = Table.ExpandTableColumn(J2, "g", {"grade_median"}),
    F1 = Table.AddColumn(E2, "female", each if [gender] = "F" then 1 else 0, Int64.Type),
    T1 = Table.AddColumn(F1, "total_pay", each [base_salary] + [overtime_pay] + [longevity_pay], type number),
    L1 = Table.AddColumn(T1, "long_service", each if [longevity_pay] > 0 then 1 else 0, Int64.Type),
    H1 = Table.AddColumn(L1, "has_range", each [minimum] <> null, type logical),
    P1 = Table.AddColumn(H1, "likely_part_time", each if [has_range] then [base_salary] < 0.9 * [minimum] else [base_salary] < 0.7 * [grade_median], type logical),
    P2 = Table.AddColumn(P1, "full_time", each if [likely_part_time] then 0 else 1, Int64.Type),
    C1 = Table.AddColumn(P2, "comparator", each [department] & " | " & [grade], type text),
    C2 = Table.AddColumn(C1, "compa_ratio", each if [has_range] then [base_salary] / [midpoint] else null, type number),
    C3 = Table.AddColumn(C2, "range_position", each if [has_range] then ([base_salary] - [minimum]) / ([maximum] - [minimum]) else null, type number),
    B1 = Table.AddColumn(C3, "below_min", each if [has_range] and not [likely_part_time] and [base_salary] < [minimum] - 0.5 then 1 else 0, Int64.Type),
    B2 = Table.AddColumn(B1, "above_max", each if [has_range] and [base_salary] > [maximum] + 0.5 then 1 else 0, Int64.Type),
    B3 = Table.AddColumn(B2, "at_max", each if [has_range] and Number.Abs([base_salary] - [maximum]) <= 0.5 then 1 else 0, Int64.Type),
    M1 = Table.AddColumn(B3, "min_lift", each if [below_min] = 1 then [minimum] - [base_salary] else 0, type number),
    S0 = Table.AddColumn(M1, "salary_band_order", each if [base_salary] < 60000 then 1 else if [base_salary] < 90000 then 2
        else if [base_salary] < 120000 then 3 else if [base_salary] < 150000 then 4 else 5, Int64.Type),
    S1 = Table.AddColumn(S0, "salary_band", each {"<$60k", "$60-90k", "$90-120k", "$120-150k", "$150k+"}{[salary_band_order] - 1}, type text),
    G1 = Table.AddColumn(S1, "governance_label", each
        if [likely_part_time] then "Exclude: likely part-time (base under 90% of grade minimum)"
        else if not [has_range] then "Check: no published FY26 range for this grade"
        else if [below_min] = 1 then "Check: full-time but below range minimum"
        else "Include", type text),
    G2 = Table.AddColumn(G1, "needs_review", each Text.StartsWith([governance_label], "Check"), type logical),
    Out = Table.RemoveColumns(G2, {"grade_median"})
in
    Out"""

GROUPS = """let
    Source = Table.Distinct(Table.SelectColumns(Employees, {"comparator", "department", "department_name", "grade", "family"}), {"comparator"}),
    Stats = Table.TransformColumnTypes(GroupStats_Source, {{"unexplained_gap", type number}, {"unexplained_p", type number}}, "en-US"),
    Joined = Table.NestedJoin(Source, {"comparator"}, Stats, {"comparator"}, "s", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Joined, "s", {"unexplained_gap", "unexplained_p"})
in
    Expanded"""

DEPTS = """let
    Source = Table.Distinct(Table.SelectColumns(Employees, {"department", "department_name"}), {"department"})
in
    Source"""

ADJ = "KEEPFILTERS(Employees[female] = 1), KEEPFILTERS(Employees[full_time] = 1)"
FT = "KEEPFILTERS(Employees[full_time] = 1)"
G = "Groups[comparator]"


def med(col: str, *filters: str) -> str:
    return f"CALCULATE(MEDIAN(Employees[{col}]), {', '.join(filters)})" if filters else f"MEDIAN(Employees[{col}])"


def gapx(men: str, women: str) -> str:
    return f"VAR m = {men}\nVAR w = {women}\nRETURN DIVIDE(m - w, m) * 100"


def groups_where(cond: str) -> str:
    return f"COUNTROWS(FILTER(VALUES({G}), {cond})) + 0"


RECON = {
    "employees": "[Employees]", "women_pct": "[Women %]", "part_time": "[Likely Part-Time]", "full_time": "[Full-Time]",
    "raw_gap_all": "[Raw Gap All %]", "median_men_ft": "[Median Base Men FT]", "median_women_ft": "[Median Base Women FT]",
    "raw_gap_ft": "[Raw Gap FT %]", "total_gap_ft": "[Total Pay Gap FT %]", "ot_share_men": "[Overtime Share Men %]",
    "ot_share_women": "[Overtime Share Women %]", "groups_tested": "[Groups Tested]", "groups_flagged": "[Groups Flagged]",
    "groups_adjust": "[Groups to Adjust]", "groups_justify": "[Groups to Justify]", "below_min": "[Below Minimum]",
    "above_max": "[Above Maximum]", "at_max": "[At Maximum]", "gap_cost": "[Gap Adjustment Cost]", "min_cost": "[Raise to Minimum Cost]",
    "total_cost": "[Total Adjustment Cost]",
}


def measures() -> list[tuple[str, str, str, str, bool]]:
    c, gp, gr, rg, ot, cost, dp, mk, co, qa, ch = ("01 Core", "02 Pay Gaps", "03 Comparator Groups", "04 Pay Ranges", "05 Overtime",
                                                   "06 Adjustment Cost", "07 Departments", "08 Market Benchmark", "09 Cohorts",
                                                   "10 Governance & QA", "11 Chart Helpers")
    out = [
        ("Employees", c, "#,0", "COUNTROWS(Employees) + 0", False),
        ("Women", c, "#,0", "CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[female] = 1)) + 0", False),
        ("Men", c, "#,0", "CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[female] = 0)) + 0", False),
        ("Women %", c, "0.0", "DIVIDE([Women], [Employees]) * 100", False),
        ("Likely Part-Time", c, "#,0", "CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[likely_part_time] = TRUE())) + 0", False),
        ("Part-Time Women %", c, "0.0", "CALCULATE([Women %], KEEPFILTERS(Employees[likely_part_time] = TRUE()))", False),
        ("Full-Time", c, "#,0", f"CALCULATE(COUNTROWS(Employees), {FT}) + 0", False),
        ("Base Payroll $M", c, "#,0.0", "DIVIDE(SUM(Employees[base_salary]), 1e6)", False),
        ("Adjusted Gap % (regression)", c, "0.00", "CALCULATE(SUM(GapTrend[adjusted_gap]), GapTrend[year] = 2025)", False),
        ("Adjusted Gap CI High %", c, "0.00", "CALCULATE(SUM(GapTrend[adjusted_ci_high]), GapTrend[year] = 2025)", False),
        ("Median Base Men FT", gp, "$#,0", med("base_salary", "KEEPFILTERS(Employees[female] = 0)", FT), False),
        ("Median Base Women FT", gp, "$#,0", med("base_salary", "KEEPFILTERS(Employees[female] = 1)", FT), False),
        ("Raw Gap FT %", gp, "0.0", gapx("[Median Base Men FT]", "[Median Base Women FT]"), False),
        ("Raw Gap All %", gp, "0.00", gapx(med("base_salary", "KEEPFILTERS(Employees[female] = 0)"), med("base_salary", "KEEPFILTERS(Employees[female] = 1)")), False),
        ("Total Pay Gap FT %", gp, "0.0", gapx(med("total_pay", "KEEPFILTERS(Employees[female] = 0)", FT), med("total_pay", "KEEPFILTERS(Employees[female] = 1)", FT)), False),
        ("Mean Gap FT %", gp, "0.0", gapx("CALCULATE(AVERAGE(Employees[base_salary]), KEEPFILTERS(Employees[female] = 0), " + FT + ")",
                                          "CALCULATE(AVERAGE(Employees[base_salary]), KEEPFILTERS(Employees[female] = 1), " + FT + ")"), False),
        # comparator groups
        ("Women FT", gr, "#,0", f"CALCULATE(COUNTROWS(Employees), {ADJ}) + 0", False),
        ("Men FT", gr, "#,0", f"CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[female] = 0), {FT}) + 0", False),
        ("Group Tested", gr, "0", f"IF(HASONEVALUE({G}), IF([Women FT] >= 3 && [Men FT] >= 3, 1, 0))", False),
        ("Group Gap %", gr, "0.0", "IF([Group Tested] = 1, [Raw Gap FT %])", False),
        ("Unexplained Gap %", gr, "0.0", "IF([Group Tested] = 1, SELECTEDVALUE(Groups[unexplained_gap]))", False),
        ("Unexplained p", gr, "0.000", "IF([Group Tested] = 1, SELECTEDVALUE(Groups[unexplained_p]))", False),
        ("Group Action", gr, "", 'VAR t = [Group Tested]\nVAR g = [Raw Gap FT %]\nVAR u = SELECTEDVALUE(Groups[unexplained_gap])\n'
         'VAR p = SELECTEDVALUE(Groups[unexplained_p])\nRETURN IF(t = 1, SWITCH(TRUE(), g < 5, "None", u >= 5 && p < 0.05, "Adjust", u >= 5, "Justify", "Explained"))', False),
        ("Groups Tested", gr, "0", groups_where("[Group Tested] = 1"), False),
        ("Groups Flagged", gr, "0", groups_where("[Group Tested] = 1 && [Raw Gap FT %] >= 5"), False),
        ("Groups Women Paid 5%+ More", gr, "0", groups_where("[Group Tested] = 1 && [Raw Gap FT %] <= -5"), False),
        ("Groups to Adjust", gr, "0", groups_where('[Group Action] = "Adjust"'), False),
        ("Groups to Justify", gr, "0", groups_where('[Group Action] = "Justify"'), False),
        ("Groups Explained", gr, "0", groups_where('[Group Action] = "Explained"'), False),
        ("Groups Needing Action", gr, "0", "[Groups to Adjust] + [Groups to Justify]", False),
        # ranges
        ("Median Compa-Ratio", rg, "0.00", "CALCULATE(MEDIAN(Employees[compa_ratio]), KEEPFILTERS(Employees[has_range] = TRUE()), " + FT + ")", False),
        ("Compa-Ratio Men", rg, "0.00", "CALCULATE([Median Compa-Ratio], KEEPFILTERS(Employees[female] = 0))", False),
        ("Compa-Ratio Women", rg, "0.00", "CALCULATE([Median Compa-Ratio], KEEPFILTERS(Employees[female] = 1))", False),
        ("Below Minimum", rg, "#,0", "SUM(Employees[below_min]) + 0", False),
        ("Above Maximum", rg, "#,0", "SUM(Employees[above_max]) + 0", False),
        ("At Maximum", rg, "#,0", "SUM(Employees[at_max]) + 0", False),
        ("At Maximum %", rg, "0.0", f"DIVIDE(CALCULATE([At Maximum], {FT}), CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[has_range] = TRUE()), {FT})) * 100", False),
        ("Employees With Range", rg, "#,0", "CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[has_range] = TRUE())) + 0", False),
        # overtime
        ("Overtime $M", ot, "#,0.0", "DIVIDE(SUM(Employees[overtime_pay]), 1e6)", False),
        ("Overtime Share Men %", ot, "0.0", "CALCULATE(DIVIDE(SUM(Employees[overtime_pay]), SUM(Employees[total_pay])) * 100, KEEPFILTERS(Employees[female] = 0), " + FT + ")", False),
        ("Overtime Share Women %", ot, "0.0", "CALCULATE(DIVIDE(SUM(Employees[overtime_pay]), SUM(Employees[total_pay])) * 100, KEEPFILTERS(Employees[female] = 1), " + FT + ")", False),
        ("Overtime Share of Total %", ot, "0.0", "DIVIDE([Overtime $M], CALCULATE([Overtime $M], ALLSELECTED(Employees))) * 100", False),
        # cost
        ("Gap Adjustment Cost", cost, "$#,0",
         f'SUMX(FILTER(VALUES({G}), [Group Action] = "Adjust"),\n    VAR u = CALCULATE(SELECTEDVALUE(Groups[unexplained_gap])) / 100\n'
         f'    RETURN CALCULATE(SUMX(Employees, VAR nb = Employees[base_salary] / (1 - u)\n'
         '        VAR capped = IF(ISBLANK(Employees[maximum]), nb, MIN(nb, Employees[maximum]))\n'
         f'        RETURN MAX(0, capped - Employees[base_salary])), {ADJ})) + 0', False),
        ("Women Lifted", cost, "#,0",
         f'SUMX(FILTER(VALUES({G}), [Group Action] = "Adjust"),\n    VAR u = CALCULATE(SELECTEDVALUE(Groups[unexplained_gap])) / 100\n'
         '    RETURN CALCULATE(COUNTROWS(FILTER(Employees, MIN(Employees[base_salary] / (1 - u), IF(ISBLANK(Employees[maximum]), 1e12, Employees[maximum])) '
         f'> Employees[base_salary])), {ADJ})) + 0', False),
        ("Raise to Minimum Cost", cost, "$#,0", "SUM(Employees[min_lift]) + 0", False),
        ("Total Adjustment Cost", cost, "$#,0", "[Gap Adjustment Cost] + [Raise to Minimum Cost]", False),
        ("Adjustment Cost % of Payroll", cost, "0.000", "DIVIDE([Total Adjustment Cost], SUM(Employees[base_salary])) * 100", False),
        ("Adjustment Cost $k", cost, "$#,0", "DIVIDE([Total Adjustment Cost], 1000)", False),
        # departments
        ("Department Status", dp, "", 'IF(HASONEVALUE(Departments[department]), SWITCH(TRUE(), [Groups to Adjust] > 0, "Adjust", [Groups to Justify] > 0, "Review", '
         '[Below Minimum] > 0, "Raise to minimum", "Equitable"))', False),
        # market
        ("US Parents (UK)", mk, "0", "COUNTROWS(UKUS)", False),
        ("US Parents Median Gap %", mk, "0.0", "MEDIAN(UKUS[median_gap])", False),
        ("US Parents at 5%+ %", mk, "0", "DIVIDE(COUNTROWS(FILTER(UKUS, UKUS[median_gap] >= 5)), COUNTROWS(UKUS)) * 100", False),
        ("UK Median Gap % (latest)", mk, "0.0", "CALCULATE(SUM(UKSummary[median_of_median_gaps]), UKSummary[year] = MAX(UKSummary[year]))", False),
        ("UK Median Gap % by Year", mk, "0.0", "SUM(UKSummary[median_of_median_gaps])", False),
        ("UK US-Parent Median Gap % by Year", mk, "0.0", "SUM(UKSummary[us_median_of_median_gaps])", False),
        ("UK Employers Filing (latest)", mk, "#,0", "CALCULATE(SUM(UKSummary[employers]), UKSummary[year] = MAX(UKSummary[year]))", False),
        ("This Employer Adjusted Gap %", mk, "0.0", "[Adjusted Gap % (regression)]", False),
        # cohorts
        ("Cohort Gap FT %", co, "0.0", "IF([Women FT] >= 3 && [Men FT] >= 3, [Raw Gap FT %])", False),
        ("Long-Service Share %", co, "0.0", "DIVIDE(SUM(Employees[long_service]), [Employees]) * 100", False),
        # trend helpers
        ("Raw Gap All % by Year", ch, "0.00", "SUM(GapTrend[raw_gap_all])", False),
        ("Adjusted Gap % by Year", ch, "0.00", "SUM(GapTrend[adjusted_gap])", False),
        ("Total Pay Gap FT % by Year", ch, "0.00", "SUM(GapTrend[total_pay_gap_ft])", False),
        ("EU Threshold %", ch, "0", "5", False),
        ("Finding Value", ch, "0.00", "SUM(Findings[value])", False),
        ("Finding p-value", ch, "0.000", "SUM(Findings[p_value])", False),
        # governance
        ("Rows Included", qa, "#,0", 'CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[governance_label] = "Include")) + 0', False),
        ("Rows Needing Review", qa, "#,0", "CALCULATE(COUNTROWS(Employees), KEEPFILTERS(Employees[needs_review] = TRUE())) + 0", False),
        ("Python Value", qa, "#,0.000", "SUM(Reconciliation[python_value])", False),
        ("DAX Value", qa, "#,0.000", "SWITCH(SELECTEDVALUE(Reconciliation[check_id]),\n" + ",\n".join(
            f'    "{k}", CALCULATE({v}, REMOVEFILTERS(Employees), REMOVEFILTERS(Groups), REMOVEFILTERS(Departments))' for k, v in RECON.items()) + ")", False),
        ("Difference", qa, "#,0.000", "IF(HASONEVALUE(Reconciliation[check_id]), [DAX Value] - [Python Value])", False),
        ("Check Status", qa, "", 'IF(HASONEVALUE(Reconciliation[check_id]), IF(ABS([Difference]) <= 0.01, "PASS", "REVIEW"))', False),
        ("Checks Passed", qa, "0", "SUMX(VALUES(Reconciliation[check_id]), IF(ABS([DAX Value] - [Python Value]) <= 0.01, 1, 0))", False),
        ("Reconciliation Status", qa, "",
         'IF([Checks Passed] = COUNTROWS(Reconciliation), "PASS (" & [Checks Passed] & " of " & COUNTROWS(Reconciliation) & ")", "REVIEW")', False),
    ]
    return out


GUIDE_COLS = ["Object", "Object Type", "Group", "What it does", "Why it was created", "What it helps find out", "Question Type", "Question it answers"]
GUIDE = [
    ("Employees", "Table", "Fact", "One row per 2025 employee: pay, FY26 range, part-time flag, comparator group, compa-ratio, range flags, governance label",
     "Holds the business logic in Power Query so every measure is a simple aggregate", "Who is paid what, against which range", "WHAT", "What is each employee paid against their range?"),
    ("Groups", "Table", "Dimension", "One row per department + grade comparator group, with the Python long-service regression result",
     "Equal-pay comparisons must be like for like: same department, same grade", "Where same-job gaps are", "WHERE", "Which job groups pay women less?"),
    ("Departments", "Table", "Dimension", "42 county departments", "Slices every page by department", "Which departments need action", "WHERE", "Which departments carry the cost?"),
    ("Ranges", "Table", "Reference", "97 FY26 grade ranges parsed from 12 published salary schedules", "Defines minimum, midpoint and maximum",
     "Below-minimum and at-maximum staff", "WHAT", "What is the published range for each grade?"),
    ("GapTrend", "Table", "Python results", "Raw, adjusted and total-pay gaps 2019-2025", "The adjusted gap needs a regression, so Python supplies it",
     "Whether the gap is closing", "HOW", "Is the gap closing?"),
    ("UKUS / UKSummary", "Table", "Benchmark", "UK gender pay gap filings 2017-2025; UK arms of 47 US companies", "A market benchmark for the 5% line",
     "How this employer compares with US companies that already report", "WHY", "How does a reporting US company look?"),
    ("Reconciliation", "Table", "QA", "21 headline figures with the Python value", "Proves DAX and Python agree", "Whether the model can be trusted", "HOW",
     "Do DAX and Python match?"),
    ("Raw Gap FT %", "Measure", "02 Pay Gaps", "(median men - median women) / median men, full-time base pay", "UK/EU reporting convention",
     "The headline unadjusted gap", "WHAT", "How much less are women paid, before any controls?"),
    ("Adjusted Gap % (regression)", "Measure", "01 Core", "Gap after grade, department and long service (OLS on log pay, robust SE)",
     "The like-for-like answer the EU directive asks for", "Whether pay is equitable for equal work", "WHY", "Is there a gap for the same work?"),
    ("Total Pay Gap FT %", "Measure", "02 Pay Gaps", "Median gap on base + overtime + longevity", "Overtime is where the gap is",
     "Whether earnings differ even when base pay does not", "WHY", "Why do men earn more in total?"),
    ("Group Action", "Measure", "03 Comparator Groups", "None / Adjust / Justify / Explained from the gap, unexplained gap and p-value",
     "Turns statistics into a decision", "Which groups need a pay change", "HOW", "What should we do about each group?"),
    ("Groups to Adjust", "Measure", "03 Comparator Groups", "Groups with an unexplained gap of 5%+ and p < 0.05", "The action list",
     "How many same-job gaps must be fixed", "WHAT", "How many groups need adjusting?"),
    ("Gap Adjustment Cost", "Measure", "06 Adjustment Cost", "Raise each full-time woman in an Adjust group by the unexplained gap, capped at grade max",
     "Budget for closing gaps", "What it costs to fix", "HOW", "What does closing the gaps cost?"),
    ("Raise to Minimum Cost", "Measure", "06 Adjustment Cost", "Lift every full-time employee below range minimum to the minimum",
     "Pay transparency means paying within the posted range", "Cost of range compliance", "HOW", "What does range compliance cost?"),
    ("Median Compa-Ratio", "Measure", "04 Pay Ranges", "Median of base / range midpoint, full-time staff with a range", "Standard comp metric",
     "Where staff sit in their ranges", "WHAT", "Are people paid above or below midpoint?"),
    ("At Maximum %", "Measure", "04 Pay Ranges", "Share of full-time staff exactly at range maximum", "Topped-out staff limit range-based raises",
     "Range compression", "WHY", "How many people are topped out?"),
    ("Department Status", "Measure", "07 Departments", "Adjust / Review / Raise to minimum / Equitable", "A one-word status per department",
     "Where HR should start", "WHERE", "Which departments need attention first?"),
    ("Reconciliation Status", "Measure", "10 Governance & QA", "PASS when every DAX value is within 0.01 of Python", "Trust in the numbers",
     "Model integrity", "HOW", "Can I trust this report?"),
]


def model_guide_m() -> str:
    return m_rows(GUIDE, GUIDE_COLS)


def write_model(root: Path, data_dir: str) -> None:
    sm = root / f"{NAME}.SemanticModel"
    (sm / "definition" / "tables").mkdir(parents=True, exist_ok=True)
    (sm / "definition.pbism").write_text(json.dumps({"$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2",
                                                     "settings": {}}, indent=2))
    (sm / ".platform").write_text(platform("SemanticModel"))
    (sm / "definition" / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1606\n\n")
    tables = ["Employees", "Groups", "Departments", "Ranges", "GapTrend", "Findings", "UKUS", "UKSummary", "Reconciliation", "Model Guide", M_]
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-US", "\tvalueFilterBehavior: independent",
             "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             "annotation PBI_QueryOrder = " + json.dumps(["DataFolder", "Employees_Source", "Ranges_Source", "GroupStats_Source", "Employees_Staging",
                                                          "Ranges_Staging", *tables]), "", "annotation __PBI_TimeIntelligenceEnabled = 0", ""]
    for i, grp in enumerate(["1 Parameters", "2 Source (raw)", "3 Staging"]):
        model += [f"queryGroup '{grp}'", "", f"\tannotation PBI_QueryGroupOrder = {i}", ""]
    model += [f"ref table {quote(t)}" for t in tables]
    (sm / "definition" / "model.tmdl").write_text("\n".join(model) + "\n")

    def shared(name, m, group):
        return f"expression {name} =\n{tmdl_expr(m, 2)}\n\tlineageTag: {tag('expr', name)}\n\tqueryGroup: '{group}'\n\n\tannotation PBI_ResultType = Table\n\n"
    ex = (f'expression DataFolder = "{data_dir}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"\tlineageTag: {tag('expr', 'DataFolder')}\n\tqueryGroup: '1 Parameters'\n\n\tannotation PBI_ResultType = Text\n\n")
    ex += shared("Employees_Source", m_csv("employees.csv", len(EMP_COLS)), "2 Source (raw)")
    ex += shared("Ranges_Source", m_csv("ranges.csv", 7), "2 Source (raw)")
    ex += shared("GroupStats_Source", m_csv("group_stats.csv", 3), "2 Source (raw)")
    ex += shared("Employees_Staging", EMP_STAGING, "3 Staging")
    ex += shared("Ranges_Staging", RANGES_STAGING, "3 Staging")
    (sm / "definition" / "expressions.tmdl").write_text(ex)

    typed = lambda cols: ",\n    Typed = Table.TransformColumnTypes(Blanks, {" + ", ".join(cols) + "}, \"en-US\")\nin\n    Typed"  # noqa: E731
    num = lambda *cs: [f'{{"{c}", type number}}' for c in cs]  # noqa: E731
    e_cols = [("employee_key", "string"), ("department", "string"), ("department_name", "string"), ("division", "string"), ("grade", "string"),
              ("family", "string"), ("gender", "string"), ("base_salary", "double", "$#,0"), ("overtime_pay", "double", "$#,0"),
              ("longevity_pay", "double", "$#,0"), ("minimum", "double", "$#,0"), ("midpoint", "double", "$#,0"), ("maximum", "double", "$#,0"),
              ("female", "int64", "0"), ("total_pay", "double", "$#,0"), ("long_service", "int64", "0"), ("has_range", "boolean"),
              ("likely_part_time", "boolean"), ("full_time", "int64", "0"), ("comparator", "string"), ("compa_ratio", "double", "0.00"),
              ("range_position", "double", "0.00"), ("below_min", "int64", "0"), ("above_max", "int64", "0"), ("at_max", "int64", "0"),
              ("min_lift", "double", "$#,0"), ("salary_band_order", "int64", "0", True), ("salary_band", "string", None, False, "salary_band_order"), ("governance_label", "string"), ("needs_review", "boolean")]
    tabs = {
        "Employees": table_tmdl("Employees", e_cols, FACT),
        "Groups": table_tmdl("Groups", [("comparator", "string"), ("department", "string"), ("department_name", "string"), ("grade", "string"),
                                        ("family", "string"), ("unexplained_gap", "double", "0.0"), ("unexplained_p", "double", "0.000")], GROUPS),
        "Departments": table_tmdl("Departments", [("department", "string"), ("department_name", "string")], DEPTS),
        "Ranges": table_tmdl("Ranges", [("grade", "string"), ("plan", "string"), ("family", "string"), ("minimum", "double", "$#,0"),
                                        ("midpoint", "double", "$#,0"), ("maximum", "double", "$#,0"), ("range_type", "string")], "let\n    Source = Ranges_Staging\nin\n    Source"),
        "GapTrend": table_tmdl("GapTrend", [("year", "int64", "0"), ("employees", "int64", "#,0"), ("women_share", "double", "0.0"), ("raw_gap_all", "double", "0.00"),
                                      ("raw_gap_ft", "double", "0.00"), ("adjusted_gap", "double", "0.00"), ("adjusted_ci_low", "double", "0.00"),
                                      ("adjusted_ci_high", "double", "0.00"), ("total_pay_gap_ft", "double", "0.00"), ("overtime_total", "double", "$#,0")],
                            m_csv("trend.csv", 10).replace("\nin\n    Blanks", typed(['{"year", Int64.Type}', '{"employees", Int64.Type}'] + num(
                                "women_share", "raw_gap_all", "raw_gap_ft", "adjusted_gap", "adjusted_ci_low", "adjusted_ci_high", "total_pay_gap_ft", "overtime_total")))),
        "Findings": table_tmdl("Findings", [("group", "string"), ("finding", "string", None, False, "order"), ("value", "double", "0.00"),
                                            ("p_value", "double", "0.000"), ("note", "string"), ("order", "int64", "0", True)],
                               m_csv("findings.csv", 6).replace("\nin\n    Blanks", typed(num("value", "p_value") + ['{"order", Int64.Type}']))),
        "UKUS": table_tmdl("UKUS", [("us_parent", "string"), ("employer", "string"), ("sector", "string"), ("median_gap", "double", "0.0"),
                                    ("mean_gap", "double", "0.0"), ("median_bonus_gap", "double", "0.0"), ("female_top_q", "double", "0.0"),
                                    ("female_lower_q", "double", "0.0")],
                           m_csv("uk_us_parents.csv", 8).replace("\nin\n    Blanks", typed(num("median_gap", "mean_gap", "median_bonus_gap", "female_top_q", "female_lower_q")))),
        "UKSummary": table_tmdl("UKSummary", [("year", "int64", "0"), ("reporting_year", "string", None, False, "year"), ("employers", "int64", "#,0"),
                                              ("median_of_median_gaps", "double", "0.0"), ("share_gap_5plus", "double", "0.0"), ("us_median_of_median_gaps", "double", "0.0")],
                                m_csv("uk_summary.csv", 6).replace("\nin\n    Blanks", typed(['{"year", Int64.Type}', '{"employers", Int64.Type}'] + num(
                                    "median_of_median_gaps", "share_gap_5plus", "us_median_of_median_gaps")))),
        "Reconciliation": table_tmdl("Reconciliation", [("order", "int64", "0", True), ("check_id", "string", None, True), ("check", "string", None, False, "order"),
                                                        ("python_value", "double", "#,0.000")],
                                     m_csv("reconciliation.csv", 4).replace("\nin\n    Blanks", typed(['{"order", Int64.Type}', '{"python_value", type number}']))),
        "Model Guide": table_tmdl("Model Guide", [(c, "string") for c in GUIDE_COLS], model_guide_m()),
    }
    for name, body in tabs.items():
        (sm / "definition" / "tables" / f"{name}.tmdl").write_text(body)
    (sm / "definition" / "tables" / f"{M_}.tmdl").write_text(measures_tmdl())
    rel = [("Employees", "comparator", "Groups", "comparator"), ("Employees", "department", "Departments", "department")]
    (sm / "definition" / "relationships.tmdl").write_text("".join(
        f"relationship {tag('rel', a, b)}\n\tfromColumn: {a}.{b}\n\ttoColumn: {c}.{d}\n\n" for a, b, c, d in rel))


# ================================================================== report (PBIR)
def measure_filter(measure: str, value: str, name: str) -> dict:
    """Visual-level filter: keep rows where a text measure equals value."""
    return {"name": name, "field": meas(measure), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "m", "Entity": M_, "Type": 0}],
                       "Where": [{"Condition": {"Comparison": {"ComparisonKind": 0, "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}},
                                                                                                         "Property": measure}},
                                                               "Right": {"Literal": {"Value": "'" + value + "'"}}}}}]}}


def notnone_filter(name: str) -> dict:
    return {"name": name, "field": meas("Group Action"), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "m", "Entity": M_, "Type": 0}],
                       "Where": [{"Condition": {"Not": {"Expression": {"Comparison": {"ComparisonKind": 0, "Left": {"Measure": {
                           "Expression": {"SourceRef": {"Source": "m"}}, "Property": "Group Action"}}, "Right": {"Literal": {"Value": "'None'"}}}}}}},
                                 {"Condition": {"Not": {"Expression": {"Comparison": {"ComparisonKind": 0, "Left": {"Measure": {
                                     "Expression": {"SourceRef": {"Source": "m"}}, "Property": "Group Action"}}, "Right": {"Literal": {"Value": "''"}}}}}}}]}}


def build() -> list[Page]:  # noqa: C901 - one block per page
    pages = []
    em = lambda c: col("Employees", c)  # noqa: E731
    gr = lambda c: col("Groups", c)  # noqa: E731
    dp = lambda c: col("Departments", c)  # noqa: E731
    dd = {"data": [{"properties": {"mode": lit("Dropdown")}}]}

    # 1 Executive Overview -----------------------------------------------------------------------------------------------
    p = Page("p1_overview", "Executive Overview", "2025 pay, FY26 ranges", "ov")
    p.kpis([("Adjusted Gap % (regression)", "Like-for-like gap %"), ("Raw Gap FT %", "Raw gap, full-time %"),
            ("Total Pay Gap FT %", "Total-pay gap %"), ("Groups to Adjust", "Groups to adjust", RED),
            ("Total Adjustment Cost", "Cost to fix / year"), ("Below Minimum", "Below range minimum", RED)])
    p.add("lineChart", M, 162, 620, 300, {"Category": [proj(col("GapTrend", "year"), "Year")],
                                          "Y": [proj(meas("Total Pay Gap FT % by Year"), "Total-pay gap, full-time"), proj(meas("Raw Gap All % by Year"), "Raw gap, all staff"),
                                                proj(meas("Adjusted Gap % by Year"), "Adjusted gap"), proj(meas("EU Threshold %"), "EU 5% line")]},
          title="The like-for-like gap stays under 1%; overtime keeps total pay apart (%)", sort=(col("GapTrend", "year"), "Ascending"),
          objects={"dataPoint": series_colors([("Total Pay Gap FT % by Year", INK), ("Raw Gap All % by Year", GREY), ("Adjusted Gap % by Year", LIME_DK),
                                               ("EU Threshold %", RED)]),
                   "lineStyles": line_styles([("EU Threshold %", 1, "dashed"), ("Adjusted Gap % by Year", 4, "solid")]), "legend": legend("Top"),
                   "categoryAxis": [{"properties": {"axisType": lit("Categorical")}}]})
    p.add("clusteredBarChart", 645, 162, W - 645 - M, 300, {"Category": [proj(dp("department_name"), "Department")],
                                                           "Y": [proj(meas("Total Adjustment Cost"), "Cost")]},
          title="Where the $949k goes: adjustment cost by department", sort=(meas("Total Adjustment Cost"), "Descending"),
          objects={"dataPoint": [{"properties": {"fill": color(INK)}}], "labels": [{"properties": {"show": lit(True), "color": color(INK)}}]},
          filters=[{"name": "cost_pos", "field": meas("Total Adjustment Cost"), "type": "Advanced",
                    "filter": {"Version": 2, "From": [{"Name": "m", "Entity": M_, "Type": 0}],
                               "Where": [{"Condition": {"Comparison": {"ComparisonKind": 1, "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}},
                                                                                                                 "Property": "Total Adjustment Cost"}},
                                                                       "Right": {"Literal": {"Value": "0D"}}}}}]}}])
    p.add("tableEx", M, 472, 760, 303, {"Values": [proj(gr("comparator"), "Group"), proj(gr("department_name"), "Department"), proj(meas("Women FT"), "Women"),
                                                   proj(meas("Men FT"), "Men"), proj(meas("Group Gap %"), "Gap %"), proj(meas("Unexplained Gap %"), "Unexplained %"),
                                                   proj(meas("Unexplained p"), "p"), proj(meas("Group Action"), "Action"), proj(meas("Gap Adjustment Cost"), "Cost")]},
          title="Needs you: job groups at 5%+ against women", sort=(meas("Group Gap %"), "Descending"),
          objects=table_fmt({"Groups.department_name": 190}), filters=[notnone_filter("flagged_only")])
    p.text("**Read-out**\n"
           "Like for like (same grade and department, long service controlled) women earn 0.51% less: under the EU 5% line.\n"
           "On base pay full-time women's median is 2.2% higher, but overtime (11.1% of men's pay, 3.0% of women's) makes total pay 5.1% lower.\n"
           "Of 165 same-job groups, 30 pay women 5%+ less: 5 must be adjusted, 7 justified, 18 are explained by long service.\n"
           "112 full-time staff sit below their published range.\n"
           "Fixing both costs $949,336 a year, 0.09% of base payroll.", 790, 472, W - 790 - M, 303, size=10)
    pages.append(p)

    # 2 Governance & QA ---------------------------------------------------------------------------------------------------
    p = Page("p2_qa", "Governance & QA", "reconciliation to the Python metrics layer", "qa")
    p.kpis([("Reconciliation Status", "Reconciliation status"), ("Checks Passed", "Checks passed (of 21)"), ("Employees", "Employee rows in the model"),
            ("Rows Needing Review", "Rows needing review", RED)])
    p.add("tableEx", M, 162, 760, 613, {"Values": [proj(col("Reconciliation", "check"), "Check"), proj(meas("Python Value"), "Python"),
                                                   proj(meas("DAX Value"), "DAX"), proj(meas("Difference"), "Diff"), proj(meas("Check Status"), "Status")]},
          title="Every headline number, DAX vs Python", objects=table_fmt({"Reconciliation.check": 330}), sort=(col("Reconciliation", "check"), "Ascending"))
    p.add("tableEx", 785, 162, W - 785 - M, 230, {"Values": [proj(em("governance_label"), "Governance label"), proj(meas("Employees"), "Employees")]},
          title="Rows by governance label", objects=table_fmt({"Employees.governance_label": 330}, wrap=True))
    p.text("**Data rules**\n"
           "Source: Montgomery County, MD open data, Employee Salaries 2025 (10,632 rows); FY26 salary schedules parsed from 12 OHR PDFs (97 grades).\n"
           "Likely part-time: base under 90% of the grade minimum (70% of the grade median where no range is published). Excluded from like-for-like tests.\n"
           "Comparator group: same department and grade, 3+ full-time women and 3+ full-time men.\n"
           "Unexplained gap and p-value per group come from Python (log pay on gender + long service, robust SE): Adjust if 5%+ and p < 0.05.\n"
           "Status turns REVIEW if any DAX value differs from Python by more than 0.01.", 785, 402, W - 785 - M, 373, size=10)
    pages.append(p)

    # 3 Job Groups ---------------------------------------------------------------------------------------------------------
    p = Page("p3_groups", "Job Groups", "same department, same grade", "gp")
    p.kpis([("Groups Tested", "Groups tested"), ("Groups Flagged", "At 5%+ against women"), ("Groups to Adjust", "Adjust", RED),
            ("Groups to Justify", "Justify"), ("Groups Explained", "Explained by long service"), ("Groups Women Paid 5%+ More", "Women paid 5%+ more")])
    p.add("slicer", M, 162, 300, 80, {"Values": [proj(dp("department_name"), "Department")]}, title="Department", objects=dict(dd))
    p.add("slicer", 325, 162, 300, 80, {"Values": [proj(gr("family"), "Pay family")]}, title="Pay family", objects=dict(dd))
    p.add("scatterChart", M, 252, 610, 523, {"Category": [proj(gr("comparator"), "Group")], "X": [proj(meas("Group Gap %"), "Raw gap (%)")],
                                             "Y": [proj(meas("Unexplained Gap %"), "Unexplained gap after long service (%)")]},
          title="Raw gap vs gap left after long service: top-right = adjust",
          objects={"dataPoint": [{"properties": {"fill": color(INK)}}], "categoryLabels": [{"properties": {"show": lit(False)}}]})
    p.add("tableEx", 635, 162, W - 635 - M, 613, {"Values": [proj(gr("comparator"), "Group"), proj(meas("Women FT"), "W"), proj(meas("Men FT"), "M"),
                                                             proj(meas("Median Base Women FT"), "Median W"), proj(meas("Median Base Men FT"), "Median M"),
                                                             proj(meas("Group Gap %"), "Gap %"), proj(meas("Unexplained Gap %"), "Unexpl. %"),
                                                             proj(meas("Group Action"), "Action")]},
          title="All 165 tested groups, largest gap first", sort=(meas("Group Gap %"), "Descending"), objects=table_fmt({"Groups.comparator": 90}),
          filters=[{"name": "tested", "field": meas("Group Tested"), "type": "Advanced",
                    "filter": {"Version": 2, "From": [{"Name": "m", "Entity": M_, "Type": 0}],
                               "Where": [{"Condition": {"Comparison": {"ComparisonKind": 0, "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}},
                                                                                                                 "Property": "Group Tested"}},
                                                                       "Right": {"Literal": {"Value": "1D"}}}}}]}}])
    pages.append(p)

    # 4 Pay Ranges ---------------------------------------------------------------------------------------------------------
    p = Page("p4_ranges", "Pay Ranges", "where full-time staff sit in the FY26 ranges", "rg")
    p.kpis([("Median Compa-Ratio", "Median compa-ratio"), ("At Maximum", "At range maximum"), ("At Maximum %", "At maximum (% of full-time)"),
            ("Below Minimum", "Below range minimum", RED), ("Above Maximum", "Above range maximum"), ("Raise to Minimum Cost", "Cost to raise to minimum")])
    p.add("clusteredBarChart", M, 162, 620, 330, {"Category": [proj(em("family"), "Pay family")],
                                                  "Y": [proj(meas("Compa-Ratio Men"), "Men"), proj(meas("Compa-Ratio Women"), "Women")]},
          title="Median compa-ratio by pay family: women sit lower in most families", sort=(em("family"), "Ascending"),
          objects={"dataPoint": series_colors([("Compa-Ratio Men", INK), ("Compa-Ratio Women", LIME_DK)]), "legend": legend("Top"),
                   "labels": [{"properties": {"show": lit(True)}}]},
          filters=[{"name": "has_range", "field": em("has_range"), "type": "Categorical",
                    "filter": {"Version": 2, "From": [{"Name": "e", "Entity": "Employees", "Type": 0}],
                               "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "e"}}, "Property": "has_range"}}],
                                                               "Values": [[{"Literal": {"Value": "true"}}]]}}}]}}])
    p.add("clusteredBarChart", 645, 162, W - 645 - M, 330, {"Category": [proj(dp("department_name"), "Department")], "Y": [proj(meas("Below Minimum"), "Below minimum")]},
          title="Full-time staff below range minimum, by department", sort=(meas("Below Minimum"), "Descending"),
          objects={"dataPoint": [{"properties": {"fill": color(RED)}}], "labels": [{"properties": {"show": lit(True)}}]})
    p.add("tableEx", M, 502, W - 2 * M, 273, {"Values": [proj(em("family"), "Pay family"), proj(meas("Full-Time"), "Full-time"), proj(meas("Women %"), "Women %"),
                                                         proj(meas("Compa-Ratio Men"), "Compa men"), proj(meas("Compa-Ratio Women"), "Compa women"),
                                                         proj(meas("At Maximum %"), "At max %"), proj(meas("Below Minimum"), "Below min"),
                                                         proj(meas("Above Maximum"), "Above max"), proj(meas("Raise to Minimum Cost"), "Cost to min")]},
          title="Range summary by pay family", sort=(meas("Full-Time"), "Descending"), objects=table_fmt({"Employees.family": 280}))
    pages.append(p)

    # 5 Overtime & Total Pay -----------------------------------------------------------------------------------------------
    p = Page("p5_overtime", "Overtime & Total Pay", "why total earnings differ when base pay does not", "ot")
    p.kpis([("Raw Gap FT %", "Base-pay gap, full-time (%)"), ("Total Pay Gap FT %", "Total-pay gap, full-time (%)", RED),
            ("Overtime Share Men %", "Overtime share of men's pay (%)"), ("Overtime Share Women %", "Overtime share of women's pay (%)"),
            ("Overtime $M", "Overtime paid ($M)")])
    p.add("clusteredBarChart", M, 162, 620, 330, {"Category": [proj(dp("department_name"), "Department")], "Y": [proj(meas("Overtime $M"), "Overtime $M")]},
          title="Overtime by department ($M): fire, police, transport and corrections", sort=(meas("Overtime $M"), "Descending"),
          objects={"dataPoint": [{"properties": {"fill": color(INK)}}], "labels": [{"properties": {"show": lit(True)}}]})
    p.add("tableEx", 645, 162, W - 645 - M, 330, {"Values": [proj(col("Findings", "finding"), "Step"), proj(meas("Finding Value"), "Gap %"),
                                                             proj(meas("Finding p-value"), "p"), proj(col("Findings", "note"), "Model")]},
          title="From raw to like-for-like (Python regression on log base pay)", objects=table_fmt({"Findings.finding": 180, "Findings.note": 160}, wrap=True),
          filters=[text_filter("Findings", "group", "Decomposition", "decomp")])
    p.add("tableEx", M, 502, W - 2 * M, 273, {"Values": [proj(dp("department_name"), "Department"), proj(meas("Full-Time"), "Full-time"), proj(meas("Women %"), "Women %"),
                                                         proj(meas("Raw Gap FT %"), "Base gap %"), proj(meas("Total Pay Gap FT %"), "Total-pay gap %"),
                                                         proj(meas("Overtime Share Men %"), "OT share men %"), proj(meas("Overtime Share Women %"), "OT share women %"),
                                                         proj(meas("Overtime $M"), "Overtime $M")]},
          title="Base vs total-pay gap by department", sort=(meas("Overtime $M"), "Descending"), objects=table_fmt({"Departments.department_name": 300}))
    pages.append(p)

    # 6 Market Benchmark ---------------------------------------------------------------------------------------------------
    p = Page("p6_market", "Market Benchmark", "UK gender pay gap filings, 2017-18 to 2025-26", "mk")
    p.kpis([("This Employer Adjusted Gap %", "This employer, adjusted (%)"), ("UK Median Gap % (latest)", "UK median employer gap (%)"),
            ("US Parents Median Gap %", "UK arms of US companies, median (%)", RED), ("US Parents at 5%+ %", "US companies at 5%+ (%)"),
            ("UK Employers Filing (latest)", "UK employers filing")])
    p.add("clusteredBarChart", M, 162, 620, 613, {"Category": [proj(col("UKUS", "us_parent"), "US company")], "Y": [proj(meas("US Parents Median Gap %"), "Median gap %")]},
          title="UK arms of US companies: median hourly gender pay gap (%)", sort=(meas("US Parents Median Gap %"), "Descending"),
          objects={"dataPoint": [{"properties": {"fill": color(INK)}}], "labels": [{"properties": {"show": lit(True)}}]})
    p.add("lineChart", 645, 162, W - 645 - M, 330, {"Category": [proj(col("UKSummary", "reporting_year"), "Reporting year")],
                                                    "Y": [proj(meas("UK US-Parent Median Gap % by Year"), "UK arms of US companies"),
                                                          proj(meas("UK Median Gap % by Year"), "All UK employers")]},
          title="UK median gap by reporting year (%)", sort=(col("UKSummary", "reporting_year"), "Ascending"),
          objects={"dataPoint": series_colors([("UK US-Parent Median Gap % by Year", INK), ("UK Median Gap % by Year", LIME_DK)]), "legend": legend("Top")})
    p.text("**Why this matters**\n"
           "The EU Pay Transparency Directive applies from June 2026; employers with 150+ staff report from June 2027, and a 5%+ unexplained "
           "gap in any category of workers triggers a joint pay assessment.\n"
           "The UK has required gap reporting since 2017. The UK arms of 47 US companies report a median gap of 14.1%, and 68% are at 5%+.\n"
           "This report is the analysis those employers now need: like-for-like gaps, a decision per job group, and a costed fix.",
           645, 502, W - 645 - M, 273, size=10)
    pages.append(p)

    # 7 Cohort Analysis ----------------------------------------------------------------------------------------------------
    p = Page("p7_cohorts", "Cohort Analysis", "pay family x salary band x long service", "co")
    p.add("pivotTable", M, 64, 690, 330, {"Rows": [proj(em("family"), "Pay family")], "Columns": [proj(em("salary_band"), "Salary band")],
                                          "Values": [proj(meas("Cohort Gap FT %"), "Gap %")]},
          title="Heatmap: full-time median gap by pay family and salary band (%)",
          objects={"values": [{"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
              "Input": meas("Cohort Gap FT %"),
              "FillRule": {"linearGradient3": {"min": {"color": {"Literal": {"Value": f"'{LIME}'"}}},
                                               "mid": {"color": {"Literal": {"Value": "'#FFFFFF'"}}, "value": {"Literal": {"Value": "0D"}}},
                                               "max": {"color": {"Literal": {"Value": f"'{RED}'"}}},
                                               "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}}}}}}}}}},
              "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"{M_}.Cohort Gap FT %"}}]})
    p.visuals[-1]["visual"]["objects"].update({"subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}],
                                               "rowHeaders": [{"properties": {"wordWrap": lit(False)}}]})
    p.add("lineClusteredColumnComboChart", 715, 64, W - 715 - M, 330, {"Category": [proj(em("salary_band"), "Salary band")],
                                                                     "Y": [proj(meas("Full-Time"), "Full-time staff")], "Y2": [proj(meas("Women %"), "Women %")]},
          title="Staff and women's share by salary band", sort=(em("salary_band"), "Ascending"),
          objects={"dataPoint": series_colors([("Full-Time", INK), ("Women %", LIME_DK)]), "legend": legend("Top")})
    p.add("tableEx", M, 404, 690, 371, {"Values": [proj(em("family"), "Pay family"), proj(meas("Employees"), "Staff"), proj(meas("Women %"), "Women %"),
                                                   proj(meas("Long-Service Share %"), "Long service %"), proj(meas("Raw Gap FT %"), "Gap %"),
                                                   proj(meas("Median Compa-Ratio"), "Compa")]},
          title="Cohort summary by pay family", sort=(meas("Employees"), "Descending"), objects=table_fmt({"Employees.family": 250}))
    p.add("columnChart", 715, 404, W - 715 - M, 371, {"Category": [proj(em("salary_band"), "Salary band")], "Series": [proj(em("gender"), "Gender")],
                                                     "Y": [proj(meas("Employees"), "Employees")]},
          title="Gender mix by salary band", sort=(em("salary_band"), "Ascending"),
          objects={"legend": legend("Top"), "dataPoint": [{"properties": {"fill": color(INK)}, "selector": {"data": [{"scopeId": {"Comparison": {
              "ComparisonKind": 0, "Left": {"Column": {"Expression": {"SourceRef": {"Entity": "Employees"}}, "Property": "gender"}},
              "Right": {"Literal": {"Value": "'M'"}}}}}]}},
              {"properties": {"fill": color(LIME_DK)}, "selector": {"data": [{"scopeId": {"Comparison": {
                  "ComparisonKind": 0, "Left": {"Column": {"Expression": {"SourceRef": {"Entity": "Employees"}}, "Property": "gender"}},
                  "Right": {"Literal": {"Value": "'F'"}}}}}]}}]})
    pages.append(p)

    # 8 How This Dashboard Works ----------------------------------------------------------------------------------------------
    p = Page("p8_how", "How This Dashboard Works", "build log, page guide, rules, open items", "hw")
    p.text("**Build log**\n"
           "Day 1: downloaded 7 years of county salary data (71,343 rows) and 12 FY27 salary-schedule PDFs; parsed the FY26 half into 97 grade ranges.\n"
           "Day 2: cleaning rules (part-time, long service), comparator groups, regression for the adjusted gap and per-group unexplained gap.\n"
           "Day 3: triage (Adjust / Justify / Explained), remediation costing, UK benchmark (11,205 filings, 47 US parents).\n"
           "Day 4: Excel adjustment model (215k formulas, 16 PASS checks), Streamlit app and grounded assistant.\n"
           "Day 5: this Power BI model generated as code (TMDL + PBIR), refreshed, reconciled 21 of 21 to Python.", M, 64, 620, 300, size=10)
    p.text("**Pages**\n"
           "Executive Overview: six KPIs, gap trend, cost by department, the groups that need a decision.\n"
           "Governance & QA: DAX vs Python for 21 figures; rows by governance label; data rules.\n"
           "Job Groups: every tested group, raw vs unexplained gap, with slicers.\n"
           "Pay Ranges: compa-ratios, at-max and below-min by family and department.\n"
           "Overtime & Total Pay: why total earnings differ; step-by-step regression.\n"
           "Market Benchmark: UK filings and US companies' UK arms.\n"
           "Cohort Analysis: heatmap, combo, summary and gender mix by salary band.\n"
           "Model Guide: every table and key measure.", 645, 64, W - 645 - M, 300, size=10)
    p.text("**Key rules**\n"
           "Gap = (median men - median women) / median men, UK/EU convention; positive = women paid less.\n"
           "Adjust: unexplained gap 5%+ and p < 0.05. Cost = raise each full-time woman by the unexplained gap, capped at the grade maximum.\n"
           "Justify: 5%+ but not statistically clear; document a gender-neutral reason. Explained: long service brings it under 5%.\n"
           "Below minimum: full-time and more than $0.50 under the FY26 minimum; cost = minimum - base.", M, 374, 620, 401, size=10)
    p.text("**Open items for the data owner (HR)**\n"
           "Confirm part-time status: the file has no FTE field, so prorated pay is inferred from the range.\n"
           "Supply hire dates: long service is only the 16+ year longevity step, not tenure.\n"
           "Confirm the 112 below-minimum staff are not trainees or on a step plan in progress.\n"
           "Job titles within a grade would sharpen comparator groups (the public file stops at grade).", 645, 374, W - 645 - M, 401, size=10)
    pages.append(p)

    # 9 Model Guide ----------------------------------------------------------------------------------------------------------
    p = Page("p9_guide", "Model Guide", "every table and key measure", "mg")
    mgc = lambda c: col("Model Guide", c)  # noqa: E731
    p.add("slicer", M, 64, 300, 80, {"Values": [proj(mgc("Object Type"), "Object type")]}, title="Object type", objects=dict(dd))
    p.add("slicer", 325, 64, 300, 80, {"Values": [proj(mgc("Question Type"), "Question type")]}, title="Question type", objects=dict(dd))
    p.add("slicer", 635, 64, 300, 80, {"Values": [proj(mgc("Group"), "Group")]}, title="Group", objects=dict(dd))
    p.text("One row per table or key measure.\nUse the filters to find your question.", 945, 64, W - 945 - M, 80, size=9)
    p.add("tableEx", M, 154, W - 2 * M, 621, {"Values": [proj(mgc(c), c) for c in GUIDE_COLS]}, title="Model guide",
          objects=table_fmt({f"Model Guide.{c}": w for c, w in zip(GUIDE_COLS, [150, 80, 110, 230, 180, 170, 70, 210])}, wrap=True))
    pages.append(p)
    return pages


THEME = {
    "name": "Pay Equity Mono Lime",
    "dataColors": [INK, LIME_DK, GREY, RED, "#5C6066", "#C2E04A", "#8A8F97", "#E9EBEE", "#333333", "#B5D33A", "#D0D3D8", "#F07C80"],
    "background": "#FFFFFF", "foreground": INK, "tableAccent": INK, "good": LIME_DK, "bad": RED, "neutral": GREY,
    "maximum": RED, "center": "#FFFFFF", "minimum": LIME,
    "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "color": INK, "fontSize": 11}, "label": {"fontFace": "Segoe UI", "color": MUTED},
                    "callout": {"fontFace": "Segoe UI Light", "color": INK}},
    "visualStyles": {
        "*": {"*": {"background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                    "border": [{"show": True, "color": {"solid": {"color": LINE}}, "radius": 18}],
                    "dropShadow": [{"show": True, "color": {"solid": {"color": "#111111"}}, "position": "Outer", "preset": "Custom",
                                    "shadowBlur": 24, "shadowDistance": 6, "angle": 90, "shadowSpread": 1, "transparency": 90}],
                    "visualTooltip": [{"show": True, "type": "Default", "titleFontColor": {"solid": {"color": "#FFFFFF"}},
                                       "valueFontColor": {"solid": {"color": LIME}}, "background": {"solid": {"color": INK}}, "transparency": 0}],
                    "visualHeader": [{"show": True, "foreground": {"solid": {"color": MUTED}}}],
                    "title": [{"show": True, "fontColor": {"solid": {"color": INK}}, "fontSize": 11, "bold": True}],
                    "categoryAxis": [{"labelColor": {"solid": {"color": MUTED}}, "gridlineShow": False}],
                    "valueAxis": [{"labelColor": {"solid": {"color": MUTED}}, "gridlineColor": {"solid": {"color": LINE}}, "gridlineStyle": "dotted"}],
                    "legend": [{"labelColor": {"solid": {"color": MUTED}}, "fontSize": 9}]}},
        "page": {"*": {"background": [{"color": {"solid": {"color": BG}}, "transparency": 0}],
                       "outspace": [{"color": {"solid": {"color": BG}}, "transparency": 0}]}},
        "tableEx": {"*": {"columnHeaders": [{"fontColor": {"solid": {"color": "#FFFFFF"}}, "backColor": {"solid": {"color": INK}}, "bold": True}],
                          "values": [{"fontColor": {"solid": {"color": INK}}, "backColorPrimary": {"solid": {"color": "#FFFFFF"}},
                                      "backColorSecondary": {"solid": {"color": "#F6F7F8"}}}],
                          "grid": [{"gridHorizontal": True, "gridHorizontalColor": {"solid": {"color": LINE}}, "gridVertical": False}]}},
        "pivotTable": {"*": {"columnHeaders": [{"fontColor": {"solid": {"color": "#FFFFFF"}}, "backColor": {"solid": {"color": INK}}, "bold": True}],
                             "rowHeaders": [{"fontColor": {"solid": {"color": INK}}, "bold": True}]}},
        "lineChart": {"*": {"lineStyles": [{"strokeWidth": 3, "showMarker": True}]}},
        "slicer": {"*": {"items": [{"fontColor": {"solid": {"color": INK}}}]}},
    },
}
THEME_FILE = "PayEquityTheme.json"
BASE_THEME = "Fluent2-CY26SU10"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"


def platform(kind: str) -> str:
    return json.dumps({"$schema": SCHEMA + "gitIntegration/platformProperties/2.0.0/schema.json",
                       "metadata": {"type": kind, "displayName": TITLE},
                       "config": {"version": "2.0", "logicalId": tag("platform", kind)}}, indent=2)


def write_report(root: Path) -> int:
    rp = root / f"{NAME}.Report"
    d = rp / "definition"
    d.mkdir(parents=True, exist_ok=True)
    (rp / "definition.pbir").write_text(json.dumps({"$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
                                                    "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2))
    (rp / ".platform").write_text(platform("Report"))
    base = rp / "StaticResources" / "SharedResources" / "BaseThemes"
    base.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "assets" / f"{BASE_THEME}.json", base / f"{BASE_THEME}.json")
    (d / "version.json").write_text(json.dumps({"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
                                                "version": "2.0.0"}, indent=2))
    res = rp / "StaticResources" / "RegisteredResources"
    res.mkdir(parents=True, exist_ok=True)
    (res / THEME_FILE).write_text(json.dumps(THEME, indent=2))
    rv = {"visual": "2.14.0", "report": "3.4.0", "page": "2.3.1"}
    (d / "report.json").write_text(json.dumps({
        "$schema": SCHEMA + "item/report/definition/report/3.3.0/schema.json",
        "themeCollection": {"baseTheme": {"name": BASE_THEME, "reportVersionAtImport": rv, "type": "SharedResources"},
                            "customTheme": {"name": THEME_FILE, "reportVersionAtImport": rv, "type": "RegisteredResources"}},
        "objects": {"section": [{"properties": {"verticalAlignment": lit("Top")}}]},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json", "type": "BaseTheme"}]},
                             {"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": THEME_FILE, "path": THEME_FILE, "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}}, indent=2))
    pages = build()
    for p in pages:
        p.write(d)
    (d / "pages" / "pages.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name}, indent=2))
    return sum(len(p.visuals) for p in pages)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(ROOT / "data") + "/", help="folder with the exported CSVs, ending in a slash")
    args = ap.parse_args()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / f"{NAME}.pbip").write_text(json.dumps({"$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                                  "settings": {"enableAutoRecovery": True}}, indent=2))
    (OUT / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    write_model(OUT, args.data_dir)
    n = write_report(OUT)
    print(f"wrote {OUT}: {len(measures())} measures, {n} visuals")


if __name__ == "__main__":
    main()
