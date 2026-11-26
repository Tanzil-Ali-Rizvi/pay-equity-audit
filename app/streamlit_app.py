"""Pay Equity Audit: Streamlit front end (soft-grey frosted cards, ink type, lime accent; red only for problems).

Run:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from payequity import agent, llm  # noqa: E402
from payequity import data as d  # noqa: E402
from payequity import metrics as m  # noqa: E402
from payequity import tools as t  # noqa: E402

BG, CARD, INK, MUTED, LINE = "#E7E9EC", "rgba(255,255,255,.62)", "#111111", "#6B7078", "#D3D7DD"
LIME, LIME_DK, RED, GREY = "#D4F25A", "#9DBA1E", "#E5484D", "#A9AEB6"
EXCEL = ROOT / "excel" / "Pay_Equity_Adjustment_Model.xlsx"
PBI_PDF = ROOT / "powerbi" / "Pay Equity Audit.pdf"
FINDINGS = ROOT / "docs" / "findings.md"

st.set_page_config(page_title="Pay Equity Audit", page_icon="◐", layout="wide")
st.markdown(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter+Tight:wght@200;300;400;600&family=JetBrains+Mono:wght@400;600&display=swap');
html, body, .stApp {{background: radial-gradient(1200px 600px at 85% -10%, #F6F7F8 0%, {BG} 55%) fixed;}}
html, body, [class*="css"], .stMarkdown, p, li, td, th {{font-family: 'Inter Tight', sans-serif; color:{INK};}}
.block-container {{padding-top: 3.2rem; max-width: 1280px;}}
h1, h2, h3, h4 {{font-family: 'Inter Tight', sans-serif !important; font-weight: 400 !important; letter-spacing: -.02em; color:{INK};}}
.mono, .lbl {{font-family:'JetBrains Mono', monospace; font-size:.68rem; letter-spacing:.12em; text-transform:uppercase; color:{MUTED};}}
.top {{display:flex; justify-content:space-between; align-items:center; margin-bottom:18px;}}
.brand {{font-family:'JetBrains Mono', monospace; font-size:.78rem; letter-spacing:.14em; text-transform:uppercase;}}
.brand b {{background:{INK}; color:#fff; padding:4px 10px; border-radius:999px; margin-right:8px; font-weight:600;}}
.pill {{display:inline-block; padding:3px 10px; border-radius:999px; font-family:'JetBrains Mono', monospace; font-size:.68rem;
        letter-spacing:.06em; text-transform:uppercase; border:1px solid {LINE}; background:rgba(255,255,255,.7); color:{INK}; white-space:nowrap;}}
.pill.lime {{background:{LIME}; border-color:{LIME};}} .pill.ink {{background:{INK}; color:#fff; border-color:{INK};}}
.pill.red {{background:{RED}; color:#fff; border-color:{RED};}} .pill.ghost {{background:transparent;}}
.card {{background:{CARD}; backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); border:1px solid rgba(255,255,255,.7);
        box-shadow: 0 1px 2px rgba(17,17,17,.04), 0 8px 30px rgba(17,17,17,.06); border-radius:22px; padding:18px 22px; height:100%;}}
.hero {{font-family:'Inter Tight', sans-serif; font-weight:200; font-size:5.2rem; line-height:1; letter-spacing:-.05em; margin:6px 0 8px 0;}}
.hero small {{font-size:2.2rem; font-weight:300;}}
.big {{font-family:'Inter Tight', sans-serif; font-weight:300; font-size:2.4rem; line-height:1.05; letter-spacing:-.03em; margin:4px 0;}}
.sub {{color:{MUTED}; font-size:.86rem; line-height:1.35;}}
.lead {{font-size:1.55rem; font-weight:300; line-height:1.25; letter-spacing:-.02em; max-width:900px; margin:0 0 6px 0;}}
.lead b {{font-weight:600;}}
.alert {{display:flex; justify-content:space-between; align-items:center; gap:14px; background:{INK}; color:#fff; border-radius:999px;
         padding:10px 12px 10px 22px; margin:16px 0 8px 0;}}
.alert span {{color:#fff; font-size:.95rem;}} .dot {{display:inline-block; width:8px; height:8px; border-radius:50%; background:{RED}; margin-right:10px;}}
.alert .go {{background:{LIME}; color:{INK}; border-radius:999px; padding:6px 14px; font-family:'JetBrains Mono', monospace; font-size:.72rem;
             letter-spacing:.08em; text-transform:uppercase; font-weight:600;}}
.row {{display:flex; justify-content:space-between; align-items:center; padding:10px 0; border-bottom:1px solid {LINE};}}
.row:last-child {{border-bottom:none;}} .row .n {{font-size:.98rem;}} .row .m {{color:{MUTED}; font-size:.8rem;}}
.who {{display:grid; grid-template-columns: repeat(3, 1fr); gap:14px; margin:6px 0 0 0;}}
.who div {{font-size:.86rem; color:{INK};}} .who b {{display:block; font-family:'JetBrains Mono', monospace; font-size:.66rem; letter-spacing:.12em;
             text-transform:uppercase; color:{MUTED}; margin-bottom:3px; font-weight:400;}}
.stTabs [data-baseweb="tab-list"] {{gap:6px; background:rgba(255,255,255,.5); border-radius:999px; padding:5px; width:fit-content;}}
.stTabs [data-baseweb="tab"] {{font-family:'JetBrains Mono', monospace; font-size:.72rem; letter-spacing:.08em; text-transform:uppercase;
                               border-radius:999px; padding:6px 14px; height:auto;}}
.stTabs [aria-selected="true"] {{background:{INK} !important; color:#fff !important;}}
.stTabs [aria-selected="true"] p {{color:#fff !important;}} .stTabs [data-baseweb="tab"] p {{font-family:'JetBrains Mono', monospace; font-size:.74rem;}}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{display:none;}}
.stButton > button, .stDownloadButton > button {{border-radius:999px; border:1px solid {INK}; font-family:'JetBrains Mono', monospace;
        font-size:.72rem; letter-spacing:.08em; text-transform:uppercase; padding:4px 16px;}}
.stButton > button[kind="primary"] {{background:{INK}; color:#fff;}} .stButton > button[kind="primary"] p {{color:#fff !important;}}
.stButton > button p, .stDownloadButton > button p {{font-family:'JetBrains Mono', monospace; font-size:.72rem; letter-spacing:.06em;}}
.stButton > button[kind="primary"]:hover {{background:#333; color:{LIME}; border-color:#333;}}
div[data-testid="stDataFrame"] {{border-radius:14px; overflow:hidden;}}
div[data-testid="stChatMessage"] {{background:{CARD}; border-radius:18px;}}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ cached data
@st.cache_data
def tool(name: str, **kw):
    return t.TOOLS[name](**kw)


@st.cache_data
def queue() -> pd.DataFrame:
    return m.remediation(d.LATEST)


@st.cache_data
def depts() -> pd.DataFrame:
    return m.departments(d.LATEST)


@st.cache_data
def groups() -> pd.DataFrame:
    return m.comparator_groups(d.LATEST)


@st.cache_data
def employees() -> pd.DataFrame:
    e = m.employee_view(d.LATEST)
    return e[e.has_range & ~e.likely_part_time].copy()


@st.cache_data
def trends() -> pd.DataFrame:
    return m.trends()


@st.cache_data
def uk_us() -> pd.DataFrame:
    return m.uk_us_parents()


@st.cache_data
def uk() -> pd.DataFrame:
    return m.uk_summary()


def card(html: str) -> None:
    st.markdown(f'<div class="card">{html}</div>', unsafe_allow_html=True)


def pill(text: str, kind: str = "") -> str:
    return f'<span class="pill {kind}">{text}</span>'


STATUS_PILL = {"Adjust": "red", "Review": "ink", "Watch": "ghost", "Equitable": "lime"}


def style(fig: go.Figure, height: int = 340, legend: bool = False) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=6, r=6, t=10, b=6), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=MUTED, size=12, family="JetBrains Mono, monospace"), showlegend=legend,
                      legend=dict(orientation="h", y=1.04, x=0, yanchor="bottom", bgcolor="rgba(0,0,0,0)"),
                      hoverlabel=dict(bgcolor=INK, font_color="#fff", bordercolor=INK, font_family="JetBrains Mono"))
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=LINE, tickfont=dict(color=MUTED, size=11))
    fig.update_yaxes(showgrid=True, gridcolor="rgba(17,17,17,.06)", zeroline=False, tickfont=dict(color=MUTED, size=11))
    return fig


def dot_columns(labels: list[str], values: list[float], step: float, now_idx: int, unit: str = "%") -> go.Figure:
    """Dot-matrix column chart: each dot is `step` units; the latest column is lime with a 'now' marker."""
    xs, ys, cs, hv = [], [], [], []
    for i, (lab, v) in enumerate(zip(labels, values)):
        n = max(int(round(abs(v) / step)), 0)
        for k in range(n):
            xs.append(lab)
            ys.append((k + .5) * step * (1 if v >= 0 else -1))
            cs.append(LIME if i == now_idx else INK)
            hv.append(f"{lab}: {v:.2f}{unit}")
    fig = go.Figure(go.Scatter(x=xs, y=ys, mode="markers", marker=dict(size=11, color=cs, line=dict(width=0)), hovertext=hv, hoverinfo="text"))
    fig.add_annotation(x=labels[now_idx], y=max(values[now_idx], 0) + step * 1.6, text="NOW", showarrow=False,
                       font=dict(family="JetBrains Mono", size=10, color=INK), bgcolor=LIME, borderpad=3)
    return fig


# ------------------------------------------------------------------ header + hero
ov = tool("overview")
rb = tool("remediation_budget")
q = queue()
adj_q = q[(q.kind == "Pay-gap group") & (q.action == "Adjust")]

st.markdown(f"""<div class="top"><div class="brand"><b>◐ Pay Equity Audit</b> Montgomery County, MD · {ov['employees']:,} employees · 2025 pay · FY26 ranges</div>
<div>{pill('EU Pay Transparency Directive · first reports June 2027', 'ghost')} {pill('Public data · reproducible', 'ghost')}</div></div>
<p class="lead">Are men and women in the <b>same job</b> paid the same, who is paid <b>outside the published range</b>, and what does it
<b>cost to fix</b>? A full pay-equity audit of a real US public employer, done the way a comp or HR analytics team would do it.</p>
<div class="who"><div><b>Who it is for</b>Comp & benefits, HR analytics, payroll and people-ops leads preparing pay-transparency reports.</div>
<div><b>What it gives you</b>A like-for-like gap, a ranked review queue, an adjustment budget and a board-ready story.</div>
<div><b>How it was built</b>Python regression + Excel model + Power BI + a grounded assistant, all reconciled to the same numbers.</div></div>""",
            unsafe_allow_html=True)
st.write("")

h1, h2, h3 = st.columns([1.25, 1.25, 1])
with h1:
    card(f"""<div class="lbl">Like-for-like gender pay gap</div><div class="hero">{ov['adjusted_gap']}<small>%</small></div>
{pill(f"under the {ov['threshold']}% line", 'lime')} {pill(f"95% CI {ov['adjusted_ci'][0]} to {ov['adjusted_ci'][1]}")}
<p class="sub" style="margin-top:10px">Women vs men in the same grade and department, with long service controlled. Raw gap across all staff:
{ov['raw_gap_all']}%.</p>""")
with h2:
    card(f"""<div class="lbl">Cost to fix every problem found</div><div class="hero">${rb['total_cost'] / 1000:,.0f}<small>k</small></div>
{pill(f"{rb['pct_payroll']}% of base payroll", 'lime')} {pill(f"{rb['people']} people")}
<p class="sub" style="margin-top:10px">${rb['gap_cost']:,} to close {rb['groups_adjust']} same-job gaps + ${rb['min_cost']:,} to lift
{rb['below_min']} people to their range minimum.</p>""")
with h3:
    card(f"""<div class="lbl">Where the gap really is</div><div class="big">{ov['total_pay_gap_full_time']}%</div>
<p class="sub">total-pay gap among full-time staff, vs {ov['raw_gap_full_time']}% on base pay. Overtime is
{tool('gap_drivers')['overtime_share_men']}% of men's pay and {tool('gap_drivers')['overtime_share_women']}% of women's.</p>
<div style="margin-top:8px">{pill('Overtime', 'ink')} {pill('not base pay', 'ghost')}</div>""")

st.markdown(f"""<div class="alert"><span><span class="dot"></span>{len(adj_q)} job groups pay women 5%+ less with no long-service explanation, and
{ov['below_min']} people sit below their published range.</span><span class="go">Review in "Needs you" →</span></div>""", unsafe_allow_html=True)

tabs = st.tabs(["Overview", "Needs you", "Departments", "Pay ranges", "Trend & market", "Ask the data", "Method & files"])

# ------------------------------------------------------------------ 1 overview
with tabs[0]:
    c = st.columns(4)
    kp = [("Groups tested", f"{ov['groups_tested']}", "same department + grade, 3+ women and 3+ men"),
          ("At 5%+ against women", f"{ov['groups_flagged']}", f"{ov['groups_adjust']} adjust · {ov['groups_justify']} justify · {ov['groups_explained']} explained"),
          ("Women", f"{ov['women_share']}%", f"{ov['part_time_women_share']}% of the {ov['part_time']} likely part-timers"),
          ("Full-time median base", f"${ov['median_women_full_time'] / 1000:,.1f}k", f"women · men ${ov['median_men_full_time'] / 1000:,.1f}k")]
    for col, (lab, v, s) in zip(c, kp):
        with col:
            card(f'<div class="lbl">{lab}</div><div class="big">{v}</div><div class="sub">{s}</div>')
    st.write("")
    a, b = st.columns([1.35, 1])
    with a:
        tr = trends()
        st.markdown('<div class="lbl">Total-pay gap, full-time staff · each dot = 0.5 points</div>', unsafe_allow_html=True)
        fig = dot_columns([str(y) for y in tr.year], tr.total_pay_gap_ft.tolist(), .5, len(tr) - 1)
        fig.update_yaxes(ticksuffix="%", range=[0, 11])
        st.plotly_chart(style(fig, 330), width="stretch")
    with b:
        gd = tool("gap_drivers")
        st.markdown('<div class="lbl">From raw to like-for-like · base pay, full-time</div>', unsafe_allow_html=True)
        steps = gd["steps"]
        fig = go.Figure(go.Bar(x=[s["gap"] for s in steps], y=[s["step"] for s in steps], orientation="h",
                               marker=dict(color=[GREY, INK, INK, LIME], line=dict(width=0)), text=[f"{s['gap']}%" for s in steps],
                               textposition="outside", textfont=dict(family="JetBrains Mono", color=INK)))
        fig.add_vline(x=5, line=dict(color=RED, dash="dot", width=1))
        fig.add_annotation(x=5, y=3.45, text="5% LINE", showarrow=False, font=dict(color=RED, size=10, family="JetBrains Mono"))
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(ticksuffix="%", range=[-3, 6.5])
        st.plotly_chart(style(fig, 330), width="stretch")
    card(f"""<div class="lbl">What this means</div><p style="margin:6px 0 0 0; font-size:1.02rem; line-height:1.5">The county is <b>equitable on
base pay</b>: once grade, department and long service are compared like for like, women earn {ov['adjusted_gap']}% less, well inside the 5%
line a pay-transparency report would trigger on. The problems are <b>local</b> (five job groups, mostly in Police and Libraries, plus
{ov['below_min']} people under their range minimum) and <b>structural</b> (overtime turns a base-pay advantage for women into a
{ov['total_pay_gap_full_time']}% total-pay gap). Fixing the local problems costs ${rb['total_cost']:,} a year.</p>""")

# ------------------------------------------------------------------ 2 needs you
with tabs[1]:
    if "decisions" not in st.session_state:
        st.session_state.decisions = {}
    dec = st.session_state.decisions
    items = q[(q.action == "Adjust") | (q.action == "Justify")].copy()
    items["order"] = items.kind.map({"Pay-gap group": 0, "Below range minimum": 1})
    items = items.sort_values(["order", "action", "cost"], ascending=[True, True, False])
    left, right = st.columns([1.55, 1])
    with right:
        budget = st.slider("Adjustment budget ($ thousands)", 0, 1500, 1000, 50, format="$%dk") * 1000
        approved = items[items.id.map(dec.get) == "Approved"]
        spent = float(approved.cost.sum())
        pending = int((~items.id.isin(dec)).sum())
        share = 0 if budget == 0 else min(spent / budget, 1.0)
        over = spent > budget
        card(f"""<div class="lbl">Approved so far</div><div class="hero" style="font-size:3.6rem">${spent:,.0f}</div>
{pill(('over budget by $' + f'{spent - budget:,.0f}') if over else ('$' + f'{budget - spent:,.0f} left'), 'red' if over else 'lime')}
{pill(f'{pending} waiting')}
<div style="height:10px; background:rgba(17,17,17,.08); border-radius:99px; margin:16px 0 6px 0; overflow:hidden">
<div style="width:{share * 100:.1f}%; height:100%; background:{RED if over else INK}; border-radius:99px"></div></div>
<p class="sub">Approving a pay-gap group raises each full-time woman in it by the unexplained gap (capped at the grade maximum).
Approving a below-minimum item raises those employees to the published minimum. Justify items cost nothing to approve: they need a
documented gender-neutral reason.</p>""")
        st.write("")
        b1, b2 = st.columns(2)
        if b1.button("Approve all fixes", type="primary", width="stretch"):
            for i in items[items.action == "Adjust"].id:
                dec[i] = "Approved"
            st.rerun()
        if b2.button("Reset", width="stretch"):
            st.session_state.decisions = {}
            st.rerun()
        if dec:
            out = items.assign(decision=items.id.map(dec).fillna("Pending"))[["id", "department_name", "kind", "action", "people", "cost", "decision"]]
            st.download_button("Download decisions (CSV)", out.to_csv(index=False), "pay_equity_decisions.csv", width="stretch")
    with left:
        st.markdown('<div class="lbl">Needs you · ranked by type, then cost</div>', unsafe_allow_html=True)
        for r in items.itertuples():
            state = dec.get(r.id, "Pending")
            tag = (pill("Adjust", "red") if r.action == "Adjust" else pill("Justify", "ink")) if r.kind == "Pay-gap group" else pill("Below minimum", "red")
            st_tag = pill(state, "lime" if state == "Approved" else "ghost")
            cost = "no cost" if r.action == "Justify" else f"${r.cost:,.0f}"
            people = f" · {r.women} women in group" if r.action == "Justify" else f" · {r.people} {'people' if r.people != 1 else 'person'}"
            with st.container(border=True):
                x1, x2, x3 = st.columns([2.6, 1, 1])
                x1.markdown(f"""<div style="display:flex; gap:8px; align-items:center; margin-bottom:4px">{tag} {st_tag}
<span class="mono">{r.id}</span></div><div class="n" style="font-size:1.02rem">{r.department_name} · grade {r.grade} ·
<b>{cost}</b>{people}</div><div class="sub">{r.detail}</div>""", unsafe_allow_html=True)
                if x2.button("Approve", key=f"a{r.id}", type="primary", width="stretch"):
                    dec[r.id] = "Approved"
                    st.rerun()
                if x3.button("Decline", key=f"d{r.id}", width="stretch"):
                    dec[r.id] = "Declined"
                    st.rerun()

# ------------------------------------------------------------------ 3 departments
with tabs[2]:
    dp = depts()
    dp = dp[dp.full_time >= 20]
    a, b = st.columns([1.1, 1])
    with a:
        st.markdown('<div class="lbl">Status by department · 20+ full-time staff</div>', unsafe_allow_html=True)
        rows = "".join(
            f"""<div class="row"><div><div class="n">{r.department_name}</div><div class="m">{r.employees:,} staff · {r.women_share:.0f}% women ·
raw gap {r.raw_gap:.1f}% · adjusted {r.adjusted_gap:.1f}%{' · $' + f'{r.remediation_cost:,.0f}' if r.remediation_cost else ''}</div></div>
{pill(r.status, STATUS_PILL[r.status])}</div>""" for r in dp.sort_values(["status", "employees"], key=lambda s: s.map(
                {"Adjust": 0, "Review": 1, "Watch": 2, "Equitable": 3}) if s.name == "status" else -s).itertuples())
        card(rows)
    with b:
        card(f"""<div class="lbl">How the status is set</div><p class="sub" style="margin-top:6px">
{pill('Adjust', 'red')} at least one same-job group with a statistically clear unexplained gap of 5%+.<br><br>
{pill('Review', 'ink')} a 5%+ gap that is not statistically clear, or a department-wide adjusted gap of 5%+.<br><br>
{pill('Watch', 'ghost')} department-wide adjusted gap between 2% and 5%.<br><br>
{pill('Equitable', 'lime')} none of the above.</p>""")
        st.write("")
        pick = st.selectbox("Department detail", dp.sort_values("employees", ascending=False).department_name.tolist())
        code = dp.loc[dp.department_name == pick, "department"].iloc[0]
        st.markdown(agent.ask(f"Tell me about {code}").text)

# ------------------------------------------------------------------ 4 pay ranges
with tabs[3]:
    pr = tool("pay_ranges")
    c = st.columns(4)
    for col, (lab, v, s) in zip(c, [("Median compa-ratio", f"{pr['median_compa_ratio']}", "base pay ÷ range midpoint"),
                                    ("At range maximum", f"{pr['at_max']:,}", f"of {pr['with_range']:,} with a published range"),
                                    ("Below minimum", f"{pr['below_min']}", "full-time, under the published floor"),
                                    ("Women lower within grade", f"{pr['grades_women_lower']}/{pr['grades_compared']}", f"grades · p = {pr['p_value']}")]):
        with col:
            card(f'<div class="lbl">{lab}</div><div class="big">{v}</div><div class="sub">{s}</div>')
    st.write("")
    e = employees()
    fams = e.family.value_counts().index.tolist()
    fam = st.radio("Pay family", fams, horizontal=True, label_visibility="collapsed")
    sub = e[e.family == fam]
    rng = np.random.default_rng(7)
    sub = sub.assign(j=rng.uniform(-.38, .38, len(sub)), pos=sub.range_position.clip(-0.6, 1.6))
    st.markdown(f'<div class="lbl">Where each full-time employee sits in their range · {fam} · 0 = minimum, 1 = maximum · '
                f'women lime, men ink</div>', unsafe_allow_html=True)
    fig = go.Figure()
    for sex, col, nm in ((0, INK, "Men"), (1, LIME_DK, "Women")):
        s = sub[sub.female == sex]
        fig.add_trace(go.Scatter(x=s.pos, y=s.j + (0.5 if sex else -0.5), mode="markers", name=nm,
                                 marker=dict(size=5, color=col, opacity=.55, line=dict(width=0)),
                                 hovertext=[f"{g} · grade {gr} · ${b:,.0f} · position {p:.2f}" for g, gr, b, p in
                                            zip(s.department_name, s.grade, s.base_salary, s.range_position)], hoverinfo="text"))
    for x, lab, colr in ((0, "MIN", RED), (0.5, "MID", GREY), (1, "MAX", INK)):
        fig.add_vline(x=x, line=dict(color=colr, width=1, dash="dot"))
        fig.add_annotation(x=x, y=1.05, yref="paper", text=lab, showarrow=False, font=dict(size=10, family="JetBrains Mono", color=colr))
    fig.update_yaxes(tickvals=[-0.5, 0.5], ticktext=["Men", "Women"], range=[-1.1, 1.1], showgrid=False)
    fig.update_xaxes(range=[-0.65, 1.65], tickformat=".0%")
    st.plotly_chart(style(fig, 330), width="stretch")
    fr = pd.DataFrame(pr["families"]).rename(columns={"family": "Pay family", "employees": "Employees", "compa_men": "Compa-ratio men",
                                                      "compa_women": "Compa-ratio women", "below_min": "Below min", "at_max_share": "At max %"})
    st.dataframe(fr, hide_index=True, width="stretch")

# ------------------------------------------------------------------ 5 trend & market
with tabs[4]:
    a, b = st.columns(2)
    tr = trends()
    with a:
        st.markdown('<div class="lbl">Gender pay gap, 2019-2025</div>', unsafe_allow_html=True)
        fig = go.Figure()
        for col, nm, colr, w in (("raw_gap_all", "Raw gap, all staff", GREY, 2), ("total_pay_gap_ft", "Total-pay gap, full-time", INK, 2),
                                 ("adjusted_gap", "Adjusted gap", LIME_DK, 3)):
            fig.add_trace(go.Scatter(x=tr.year, y=tr[col], name=nm, mode="lines+markers", line=dict(color=colr, width=w), marker=dict(size=7)))
        fig.add_hline(y=5, line=dict(color=RED, dash="dot", width=1))
        fig.update_yaxes(ticksuffix="%")
        st.plotly_chart(style(fig, 360, legend=True), width="stretch")
    with b:
        u = uk_us().head(12).iloc[::-1]
        ub = tool("uk_benchmark")
        st.markdown(f'<div class="lbl">UK arms of US companies · median hourly gap · {ub["reporting_year"]}</div>', unsafe_allow_html=True)
        fig = go.Figure(go.Bar(x=u.median_gap, y=u.us_parent, orientation="h", marker=dict(color=INK), text=[f"{v:.1f}%" for v in u.median_gap],
                               textposition="outside", textfont=dict(family="JetBrains Mono", color=INK)))
        fig.add_vline(x=ov["adjusted_gap"], line=dict(color=LIME_DK, width=3))
        fig.add_annotation(x=ov["adjusted_gap"], y=1.02, yref="paper", text="THIS EMPLOYER (ADJ.)", showarrow=False, xanchor="left",
                           font=dict(size=10, family="JetBrains Mono", color=INK), bgcolor=LIME)
        fig.update_xaxes(ticksuffix="%", range=[0, 47])
        fig.update_yaxes(showgrid=False)
        st.plotly_chart(style(fig, 360), width="stretch")
    card(f"""<div class="lbl">Why the market comparison matters</div><p style="margin:6px 0 0 0; line-height:1.5">US companies with staff in Europe
must report gender pay gaps under the EU Pay Transparency Directive (first reports due June 2027, with a joint pay assessment wherever an
unexplained gap reaches 5%). The UK has required this since 2017: {ub['employers_latest']:,} employers filed for {ub['reporting_year']}, with a
median gap of {ub['median_gap_latest']}%. The UK arms of {ub['us_parents']} US companies sit at a median of <b>{ub['us_median_gap']}%</b>, and
{ub['us_share_gap_5plus']}% of them are at 5%+. This is the analysis those employers now need to run.</p>""")

# ------------------------------------------------------------------ 6 ask
with tabs[5]:
    mode = "LLM with tools" if llm.enabled() else "offline planner (no API key needed)"
    st.markdown(f'<div class="lbl">Grounded assistant · {mode} · every number must come from a tool result or the answer is rejected</div>',
                unsafe_allow_html=True)
    sugg = ["Is our pay fair?", "Which groups need adjusting?", "What is going on in POL grade 15?", "Does it fit a $800k budget?",
            "Why is there a gap in total pay?", "How does Goldman Sachs do in the UK?", "How has the gap changed since 2019?"]
    cols = st.columns(4)
    for i, s in enumerate(sugg):
        if cols[i % 4].button(s, key=f"s{i}", width="stretch"):
            st.session_state["ask"] = s
    asked = st.chat_input("Ask about gaps, groups, departments, ranges, cost or the UK benchmark")
    question = asked or st.session_state.pop("ask", None)
    if "chat" not in st.session_state:
        st.session_state.chat = []
    if question:
        ans = agent.ask(question)
        st.session_state.chat.append((question, ans))
    for qq, ans in reversed(st.session_state.chat[-6:]):
        with st.chat_message("user"):
            st.write(qq)
        with st.chat_message("assistant"):
            st.markdown(ans.text)
            st.markdown(" ".join([pill(f"tool · {c['tool']}", "ghost") for c in ans.calls] +
                                 [pill("grounded" if ans.grounded else "fallback", "lime" if ans.grounded else "ink")]), unsafe_allow_html=True)

# ------------------------------------------------------------------ 7 method & files
with tabs[6]:
    a, b = st.columns([1.3, 1])
    with a:
        card(f"""<div class="lbl">Method</div><ol style="margin:8px 0 0 18px; line-height:1.55; font-size:.95rem">
<li><b>Data.</b> {ov['employees']:,} employees from the county's open salary file (calendar 2025) joined to the FY26 salary schedules parsed
from 12 published PDFs (97 grades).</li>
<li><b>Clean.</b> Pay below 90% of the grade minimum is treated as part-time and excluded from like-for-like tests
({ov['part_time']} people, {ov['part_time_women_share']}% women).</li>
<li><b>Gap.</b> Raw median gap (UK/EU convention), then an OLS regression of log base pay on gender with grade, department and long-service
controls and robust standard errors.</li>
<li><b>Groups.</b> {ov['groups_tested']} same-department, same-grade groups with 3+ women and 3+ men. Groups at 5%+ are re-tested with long
service controlled: <b>Adjust</b> if the unexplained gap stays 5%+ and p &lt; 0.05, <b>Justify</b> if not statistically clear,
<b>Explained</b> if it falls under 5%.</li>
<li><b>Cost.</b> Raise women in Adjust groups by the unexplained gap (capped at grade max); raise anyone below the minimum to the minimum.</li>
<li><b>Reconcile.</b> The same totals are rebuilt in Excel formulas and Power BI DAX and checked against Python.</li></ol>""")
    with b:
        card("""<div class="lbl">Limits</div><p class="sub" style="margin-top:6px; line-height:1.5">Public data has no job title below grade, no
hire date (long service is the 16+ year longevity step), no performance ratings and no hours worked. A flag is a prompt to review with
HR and counsel, not proof of discrimination.</p>""")
        st.write("")
        if EXCEL.exists():
            st.download_button("Excel adjustment model", EXCEL.read_bytes(), EXCEL.name, width="stretch")
        if PBI_PDF.exists():
            st.download_button("Power BI report (PDF)", PBI_PDF.read_bytes(), PBI_PDF.name, width="stretch")
        if FINDINGS.exists():
            st.download_button("Findings memo (Markdown)", FINDINGS.read_bytes(), FINDINGS.name, width="stretch")
        st.markdown(f'<p class="sub" style="margin-top:10px">Sources: Montgomery County open data (Employee Salaries 2025); Montgomery County OHR '
                    f'FY26 salary schedules; UK Government Equalities Office gender pay gap service, 2017-18 to {tool("uk_benchmark")["reporting_year"]}.</p>',
                    unsafe_allow_html=True)
