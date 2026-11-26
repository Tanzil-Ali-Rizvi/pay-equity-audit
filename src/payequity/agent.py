"""Pay-equity assistant: plans tool calls, runs them, and answers only from their results.

Offline mode (default): a deterministic planner maps the question to one governed tool and templates write the answer.
LLM mode (LLM_BASE_URL + LLM_MODEL set): the model picks tools through OpenAI-style function calling (max 4 rounds); a grounding
check rejects any number that is not in the tool results and falls back to the template answer.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from . import llm
from .tools import TOOL_SPECS, TOOLS, resolve_department, resolve_group, resolve_metric

UK = re.compile(r"\b(uk|u\.k\.|britain|british|england|london|benchmark\w*|market|other (companies|employers)|peers?|industry|sector"
                r"|goldman|morgan stanley|jpmorgan|jp morgan|citi\w*|bank of america|merrill|apple|google|alphabet|amazon|microsoft|meta"
                r"|netflix|oracle|ibm|intel|accenture|salesforce|bloomberg|blackrock|disney|pfizer|boeing|mcdonald'?s|starbucks|uber|costco"
                r"|us companies|american companies|private sector)\b", re.I)
COMPANY = re.compile(r"\b(goldman( sachs)?|morgan stanley|jpmorgan|jp morgan|citi(group)?|bank of america|merrill|apple|google|alphabet|amazon"
                     r"|microsoft|meta|netflix|oracle|ibm|intel|accenture|salesforce|bloomberg|blackrock|disney|pfizer|boeing|mcdonald'?s"
                     r"|starbucks|uber|costco|honeywell|kbr|american express|mastercard|dell|cisco|pepsico)\b", re.I)
COMPANY_KEY = {"jp morgan": "jpmorgan", "merrill": "bank of america", "google": "alphabet", "citi": "citigroup", "goldman": "goldman sachs"}
TREND = re.compile(r"\b(trend\w*|over time|since 2019|history|historical|year by year|changed?|improv\w*|getting (better|worse)|each year)\b", re.I)
DRIVERS = re.compile(r"\b(why|explain\w*|driv\w*|caus\w*|overtime|total pay|decompos\w*|what explains|where does .* come from|because)\b", re.I)
RANGES = re.compile(r"\b(compa[- ]?ratios?|range|ranges|band|bands|maximum|minimum|midpoint|topped out|top of (the )?range|at max)\b", re.I)
BUDGET = re.compile(r"\b(cost|costs|budget|afford|how much|price tag|spend|dollars|\$|fix it|remediat\w*|true[- ]up)\b", re.I)
QUEUE = re.compile(r"\b(adjust|justify|explained|queue|review list|needs? (a )?(decision|review|action)|which groups|what groups|flagged groups"
                   r"|groups? (to|that need)|action list|to-?do|below (the )?(range )?minimum|under the minimum|underpaid)\b", re.I)
RANK = re.compile(r"\b(which departments?|what departments?|rank\w*|top|worst|best|highest|lowest|most|least|largest|biggest)\b", re.I)
OVERVIEW = re.compile(r"\b(overview|summary|summar\w*|big picture|headline|overall|whole (county|employer|workforce)|are we (fair|equitable|compliant)"
                      r"|is (pay|the county) (fair|equitable)|pay gap|gender gap|how fair)\b", re.I)
BUDGET_NUM = re.compile(r"\$\s?(\d[\d,.]*)\s*(k|m|million|thousand)?|\b(\d[\d,.]*)\s*(k|m|million|thousand)\b", re.I)


@dataclass
class Answer:
    question: str
    text: str
    calls: list[dict] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)
    mode: str = "offline"
    grounded: bool = True
    ungrounded: list[str] = field(default_factory=list)


def _budget(q: str) -> float | None:
    mm = BUDGET_NUM.search(q)
    if not mm:
        return None
    num, unit = (mm.group(1), mm.group(2)) if mm.group(1) else (mm.group(3), mm.group(4))
    v = float(num.replace(",", ""))
    mult = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}.get((unit or "").lower(), 1)
    return v * mult


def _queue_action(q: str) -> str:
    if re.search(r"\b(below|under) (the )?(range )?minimum|underpaid\b", q, re.I):
        return "Below minimum"
    if re.search(r"\bjustif\w*", q, re.I):
        return "Justify"
    if re.search(r"\bexplained\b", q, re.I):
        return "Explained"
    if re.search(r"\b(all|everything|whole queue|full list)\b", q, re.I):
        return "all"
    return "Adjust"


def plan(question: str) -> list[dict]:
    q = question
    group = resolve_group(q)
    dept = resolve_department(q)
    metric = resolve_metric(q)
    if COMPANY.search(q) or (UK.search(q) and not dept):
        c = COMPANY.search(q)
        args = {"company": COMPANY_KEY.get(c.group(0).lower(), c.group(0))} if c else {}
        return [{"tool": "uk_benchmark", "args": args}]
    if group:
        return [{"tool": "group_detail", "args": {"group": group}}]
    if dept and not re.search(r"\bwhich departments?\b", q, re.I):
        return [{"tool": "department_profile", "args": {"department": dept}}]
    if TREND.search(q):
        return [{"tool": "trend", "args": {}}]
    if RANK.search(q) and re.search(r"\bdepartments?\b", q, re.I):
        order = "lowest" if re.search(r"\b(lowest|least|smallest|fewest|best)\b", q, re.I) else "highest"
        return [{"tool": "rank_departments", "args": {"metric": metric or "raw_gap", "order": order}}]
    if re.search(r"\bovertime\b", q, re.I):
        return [{"tool": "gap_drivers", "args": {}}]
    if BUDGET.search(q) and not QUEUE.search(q):
        b = _budget(q)
        return [{"tool": "remediation_budget", "args": {"budget": b} if b else {}}]
    if QUEUE.search(q):
        return [{"tool": "review_queue", "args": {"action": _queue_action(q)}}]
    if RANGES.search(q):
        return [{"tool": "pay_ranges", "args": {}}]
    if DRIVERS.search(q):
        return [{"tool": "gap_drivers", "args": {}}]
    return [{"tool": "overview", "args": {}}]


def _usd(v) -> str:
    return "n/a" if v is None else f"${v:,}"


def _p(v) -> str:
    return "p < 0.001" if v == 0 else f"p = {v}"


def _pct(v) -> str:
    return "n/a" if v is None else f"{v}%"


def _render(call: dict, r: dict) -> str:  # noqa: C901 - one template per tool
    t = call["tool"]
    if "error" in r:
        return f"I could not answer that from the data: {r['error']}."
    if t == "overview":
        direction = "more" if r["raw_gap_full_time"] < 0 else "less"
        return (f"{r['employer']}, {r['year']}: {r['employees']:,} employees, {r['women_share']}% women.\n\n"
                f"- **Like-for-like (adjusted) gap: {r['adjusted_gap']}%** after grade, department and long service "
                f"(95% CI {r['adjusted_ci'][0]} to {r['adjusted_ci'][1]}), well under the {r['threshold']}% line.\n"
                f"- Raw median gap: {r['raw_gap_all']}% for all staff; among full-time staff women's median base is {_usd(r['median_women_full_time'])} "
                f"vs men's {_usd(r['median_men_full_time'])} (women paid {abs(r['raw_gap_full_time'])}% {direction}). "
                f"{r['part_time']} likely part-timers are {r['part_time_women_share']}% women.\n"
                f"- Total-pay gap, full-time: {r['total_pay_gap_full_time']}%, driven by overtime.\n"
                f"- {r['groups_tested']} same-job groups tested: {r['groups_flagged']} at {r['threshold']}%+ against women; "
                f"{r['groups_adjust']} need adjusting, {r['groups_justify']} need a documented reason, {r['groups_explained']} are explained "
                f"by long service.\n"
                f"- {r['below_min']} full-time employees are paid below their published range.\n\n"
                f"Fixing both costs **{_usd(r['remediation_cost'])}** for {r['remediation_people']} people, {r['remediation_pct_payroll']}% of base "
                f"payroll. Source: {r['source']}.")
    if t == "department_profile":
        fl = "; ".join(f"{g['group']} gap {g['gap']}% ({g['unexplained_gap']}% unexplained): {g['action']}" for g in r["flagged_groups"])
        return (f"**{r['department']}** ({r['code']}), status **{r['status']}**: {r['employees']:,} employees ({r['full_time']:,} full-time), "
                f"{r['women_share']}% women. Raw median gap {r['raw_gap']}%; adjusted gap {r['adjusted_gap']}% ({_p(r['adjusted_p'])}). "
                f"{r['groups_tested']} same-job groups tested, {r['groups_flagged']} at 5%+ against women" + (f": {fl}." if fl else ".") +
                f" {r['below_min']} below range minimum. Cost to fix: {_usd(r['remediation_cost'])}.")
    if t == "group_detail":
        sig = "statistically clear" if r["unexplained_p"] is not None and r["unexplained_p"] < 0.05 else "not statistically clear"
        act = {"Adjust": f"**Adjust**: raising {r['women_lifted']} women by the unexplained gap costs {_usd(r['cost'])}.",
               "Justify": "**Justify**: document a gender-neutral reason (for example time in grade or a skills premium) or adjust.",
               "Explained": "**Explained**: long service accounts for the gap.",
               "None": f"No action: under the {r['threshold']}% line."}[r["action"]]
        return (f"**{r['group']}** ({r['department']}, grade {r['grade']}, {r['pay_family']}): {r['women']} women, {r['men']} men. "
                f"Median base women {_usd(r['median_women'])}, men {_usd(r['median_men'])}: raw gap {r['raw_gap']}% ({_p(r['p_value'])}). "
                f"Long service: {r['long_service_women_pct']}% of women, {r['long_service_men_pct']}% of men. After long service, "
                f"{r['unexplained_gap']}% is unexplained ({_p(r['unexplained_p'])}, {sig}). At grade minimum: {r['women_at_min']} women, "
                f"{r['men_at_min']} men.\n\n{act}")
    if t == "review_queue":
        rows = "\n".join(f"| {x['id']} | {x['department']} | {x['kind']} | {_pct(x['gap'])} | {_pct(x['unexplained_gap'])} | {x['people']} | "
                         f"{_usd(x['cost'])} |" for x in r["list"])
        lead = {"Adjust": "Groups to adjust (unexplained gap of 5%+, statistically clear)",
                "Justify": "Groups to justify (unexplained gap of 5%+, not statistically clear: document a reason or adjust)",
                "Explained": "Groups explained by long service (no pay change needed)",
                "Below minimum": "Employees below the published range minimum, by group", "all": "Full review queue"}.get(r["action"], r["action"])
        return (f"{lead}: {r['items']} items, {r['people']} people, {_usd(r['cost'])}.\n\n"
                "| ID | Department | Type | Gap | Unexplained | People | Cost |\n|---|---|---|---|---|---|---|\n" + rows)
    if t == "remediation_budget":
        s = (f"Fixing pay costs **{_usd(r['total_cost'])} a year** for {r['people']} people, {r['pct_payroll']}% of the "
             f"${r['base_payroll_m']:,}M base payroll: {_usd(r['gap_cost'])} to close the gaps in the {r['groups_adjust']} groups to adjust, "
             f"and {_usd(r['min_cost'])} to bring {r['below_min']} employees up to their range minimum.")
        if "budget" in r:
            verdict = f"covers it with {_usd(r['headroom'])} to spare" if r["fits"] else f"falls short by {_usd(abs(r['headroom']))}"
            s += f" A {_usd(r['budget'])} budget {verdict}."
        return s
    if t == "gap_drivers":
        steps = " → ".join(f"{x['step']} {x['gap']}%" for x in r["steps"])
        ot = ", ".join(f"{x['department']} {x['share']}%" for x in r["overtime_departments"])
        return (f"Step by step (full-time staff, regression on log base pay): {steps}. Women sit in better-paid grades overall, so the raw gap "
                f"is negative; within the same grade men earn a little more, and department and long service explain most of that.\n\n"
                f"The real gap is in **overtime**: base pay gap {r['base_gap_full_time']}% but total-pay gap {r['total_pay_gap_full_time']}%. "
                f"Overtime is {r['overtime_share_men']}% of men's pay and {r['overtime_share_women']}% of women's (median ${r['median_overtime_men']:,} "
                f"vs ${r['median_overtime_women']:,}). ${r['overtime_total_m']}M of overtime, {r['overtime_top10_share']}% of it to the top 10% of "
                f"earners; by department: {ot}.")
    if t == "pay_ranges":
        fam = "; ".join(f"{x['family']}: compa-ratio men {x['compa_men']}, women {x['compa_women']}, {x['at_max_share']}% at max"
                        for x in r["families"][:5])
        return (f"Median compa-ratio (base pay / range midpoint) {r['median_compa_ratio']}. {r['below_min']} full-time employees are below "
                f"their range minimum, {r['above_max']} above the maximum and {r['at_max']:,} sit exactly at the maximum. Within grade, women's "
                f"compa-ratio is lower in {r['grades_women_lower']} of {r['grades_compared']} grades and higher in {r['grades_women_higher']} "
                f"(p = {r['p_value']}).\n\nBy pay family: {fam}.")
    if t == "trend":
        rows = "\n".join(f"| {x['year']} | {x['raw_gap_all']}% | {x['adjusted_gap']}% | {x['total_pay_gap_full_time']}% |" for x in r["series"])
        f, la = r["first"], r["latest"]
        return (f"The raw gap fell from {f['raw_gap_all']}% in {f['year']} to {la['raw_gap_all']}% in {la['year']}; the adjusted gap peaked at "
                f"{r['adjusted_peak']}% in {r['adjusted_peak_year']} and is {la['adjusted_gap']}% now.\n\n"
                "| Year | Raw gap (all) | Adjusted gap | Total-pay gap (full-time) |\n|---|---|---|---|\n" + rows)
    if t == "uk_benchmark":
        top = ", ".join(f"{x['company']} {x['median_gap']}%" for x in r["top_us"])
        sec = ", ".join(f"{x['sector']} {x['median_gap']}%" for x in r["sectors"])
        s = ""
        if "company" in r:
            c = r["company"]
            s = (f"**{c['company']}** ({c['uk_entity']}): median hourly gap {c['median_gap']}% (mean {c['mean_gap']}%, bonus {c['bonus_gap']}%); "
                 f"women are {c['female_top_q']}% of the top pay quarter and {c['female_lower_q']}% of the bottom. It was {c['first_median_gap']}% "
                 f"in its first filing ({c['first_year']}). Rank {c['rank']} of {c['of']} US companies with UK filings.\n\n")
        elif "company_error" in r:
            s = f"I could not find that company: {r['company_error']}.\n\n"
        return (s + f"UK employers with 250+ staff must publish their gap: {r['employers_latest']:,} filed for {r['reporting_year']}. The median "
                f"employer's median gap was {r['median_gap_first']}% in the first year and {r['median_gap_latest']}% now; {r['share_gap_5plus']}% "
                f"are at 5%+. The UK arms of {r['us_parents']} US companies have a median gap of {r['us_median_gap']}% and {r['us_share_gap_5plus']}% "
                f"are at 5%+. Widest: {top}. Widest sectors: {sec}.")
    if t == "rank_departments":
        rows = ", ".join(f"{x['department']} {x['value']:,}" if isinstance(x["value"], int) else f"{x['department']} {x['value']}"
                         for x in r["departments"])
        return f"{r['metric']}, {r['order']} first ({r['scope']}, {r['count']} departments): {rows}."
    return json.dumps(r)


_NUM = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?:e-?\d+)?")


def _norm(t: str) -> str:
    t = t.replace(",", "").lstrip("-+")
    if "e" in t.lower():
        return f"{float(t):.1e}"
    return t.rstrip("0").rstrip(".") if "." in t else t


def _numbers(obj) -> set[str]:
    out: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out |= _numbers(v) | _numbers(k)
    elif isinstance(obj, list):
        for v in obj:
            out |= _numbers(v)
    elif isinstance(obj, bool) or obj is None:
        pass
    elif isinstance(obj, (int, float)):
        x = float(obj)
        for s in (f"{x:g}", f"{x:.1f}", f"{x:.0f}", f"{x:.2f}", f"{abs(x):g}", f"{abs(x):.1f}", f"{abs(x):.2f}"):
            out.add(_norm(s))
    elif isinstance(obj, str):
        out |= {_norm(mm.group(0)) for mm in _NUM.finditer(obj)}
    return out


# 95% CI, 5% threshold, 10% of earners, the 2019-2025 window, 250+ staff, "1 of N", 0.05 significance, 3+ women and men
ALLOWED_CONSTANTS = {"95", "5", "10", "2019", "2025", "250", "1", "0.05", "0.001", "3"}


def check_grounding(text: str, results: list[dict]) -> list[str]:
    allowed = set().union(*[_numbers(r) for r in results]) if results else set()
    return [mm.group(0) for mm in _NUM.finditer(text) if _norm(mm.group(0)) not in allowed | ALLOWED_CONSTANTS]


def run(calls: list[dict]) -> list[dict]:
    return [TOOLS[c["tool"]](**c["args"]) for c in calls]


SYSTEM = ("You are a pay-equity analyst assistant for Montgomery County, Maryland (10,632 employees, 2025 pay, FY26 salary ranges), with "
          "UK gender pay gap filings as a market benchmark. Use the tools to get facts, then answer in 2-6 sentences, bullets or a small "
          "table. Use ONLY numbers returned by the tools, copied exactly; do not compute new numbers. A flag is a prompt to review, not "
          "proof of discrimination; do not give legal advice.")


def ask(question: str) -> Answer:
    if not llm.enabled():
        calls = plan(question)
        results = run(calls)
        text = "\n\n".join(_render(c, r) for c, r in zip(calls, results))
        bad = check_grounding(text, results)
        return Answer(question, text, calls, results, "offline", not bad, bad)
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    calls, results, msg = [], [], {}
    try:
        for _ in range(4):
            msg = llm.chat(msgs, tools=TOOL_SPECS)
            msgs.append(msg)
            if not msg.get("tool_calls"):
                break
            for tc in msg["tool_calls"]:
                name, args = tc["function"]["name"], json.loads(tc["function"].get("arguments") or "{}")
                res = TOOLS[name](**args) if name in TOOLS else {"error": f"unknown tool {name}"}
                calls.append({"tool": name, "args": args})
                results.append(res)
                msgs.append({"role": "tool", "tool_call_id": tc.get("id", name), "content": json.dumps(res)})
    except Exception:  # noqa: BLE001 - any endpoint failure falls back to the governed offline answer
        msg = {}
    text = (msg.get("content") or "").strip()
    bad = check_grounding(text, results)
    if text and results and not bad:
        return Answer(question, text, calls, results, "llm")
    calls = calls or plan(question)
    results = results or run(calls)
    fallback = "\n\n".join(_render(c, r) for c, r in zip(calls, results))
    return Answer(question, fallback, calls, results, "llm-fallback", True, bad)
