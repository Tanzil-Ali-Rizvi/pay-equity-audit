"""Evaluate the pay-equity assistant and the headline statistical claims. Gates CI.

1. tool selection   the offline planner picks the expected tool with the expected key arguments
                    (questions.yaml gated; held_out.yaml reported, written after the build set and never tuned on)
2. grounding        every offline answer and every department and group answer passes the grounding check
3. tamper           altering any number in an answer must be caught by the grounding check
4. claims           (a) the adjusted gap is under the 5% line with its 95% CI upper bound under 5%;
                    (b) overtime widens the gap: total-pay gap above base-pay gap among full-time staff;
                    (c) fixing every Adjust group and below-minimum salary costs under 0.1% of base payroll
Writes evals/results.json and evals/results.md; exits 1 if a gate fails.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from payequity import agent, metrics  # noqa: E402
from payequity import data as d  # noqa: E402


def _eq(a, b) -> bool:
    return str(a).lower() == str(b).lower()


def score_tools(cases: list[dict], misses: list[str]) -> tuple[int, int]:
    ok = 0
    for c in cases:
        got = agent.plan(c["q"])[0]
        want = c.get("args") or {}
        if got["tool"] == c["tool"] and all(_eq(got["args"].get(k), v) for k, v in want.items()):
            ok += 1
        else:
            misses.append(f"{c['q']} -> expected {c['tool']} {want}, got {got}")
    return ok, len(cases)


def tamper(text: str) -> list[tuple[str, str]]:
    out = []
    for mm in re.finditer(r"(?<![\w.-])\d[\d,]*(?:\.\d+)?", text):
        raw = mm.group(0).replace(",", "")
        dec = len(raw.split(".")[1]) if "." in raw else 0
        new = f"{float(raw) * 1.1 + 1:.{dec}f}"
        out.append((text[:mm.start()] + new + text[mm.end():], new))
    return out


def main() -> int:
    qs = yaml.safe_load((ROOT / "evals" / "questions.yaml").read_text())
    ho = yaml.safe_load((ROOT / "evals" / "held_out.yaml").read_text())
    misses, ho_misses = [], []
    t_ok, t_n = score_tools(qs, misses)
    h_ok, h_n = score_tools(ho, ho_misses)

    extra = [f"Tell me about {r.department}" for r in metrics.departments(d.LATEST).itertuples()]
    extra += [f"Group {r.comparator}" for r in metrics.comparator_groups(d.LATEST).itertuples() if r.action != "None"]
    g_ok = g_n = c_ok = c_n = collisions = 0
    for q in [c["q"] for c in qs + ho] + extra:
        a = agent.ask(q)
        g_n += 1
        g_ok += int(a.grounded)
        if not a.grounded:
            misses.append(f"ungrounded answer: {q} {a.ungrounded}")
        allowed = set().union(*[agent._numbers(r) for r in a.results]) | agent.ALLOWED_CONSTANTS
        for bad, new in tamper(a.text):
            if agent._norm(new) in allowed:
                collisions += 1
                continue
            c_n += 1
            c_ok += int(bool(agent.check_grounding(bad, a.results)))

    h = metrics.headline(d.LATEST)
    claim = {"adjusted_gap": h["adjusted_gap"], "adjusted_ci_high": h["adjusted_ci_high"], "base_gap_ft": h["raw_gap_ft"],
             "total_pay_gap_ft": h["total_pay_gap_ft"], "remediation_pct_payroll": h["remediation_pct_payroll"]}
    claim_ok = (claim["adjusted_gap"] < d.EU_THRESHOLD and claim["adjusted_ci_high"] < d.EU_THRESHOLD
                and claim["total_pay_gap_ft"] > claim["base_gap_ft"] and claim["remediation_pct_payroll"] < 0.1)
    res = {
        "tool_selection": {"passed": t_ok, "total": t_n, "score": t_ok / t_n, "gate": 0.95},
        "grounding": {"passed": g_ok, "total": g_n, "score": g_ok / g_n, "gate": 1.0},
        "tamper_caught": {"passed": c_ok, "total": c_n, "score": c_ok / c_n, "gate": 1.0},
        "claims": {"passed": int(claim_ok), "total": 1, "score": float(claim_ok), "gate": 1.0, **claim},
    }
    held = {"passed": h_ok, "total": h_n, "score": h_ok / h_n}
    passed = all(v["score"] >= v["gate"] for v in res.values())
    (ROOT / "evals" / "results.json").write_text(json.dumps(
        {"results": res, "held_out_tool_selection": held, "misses": misses, "held_out_misses": ho_misses,
         "tamper_collisions_skipped": collisions, "passed": passed}, indent=2, default=float))
    md = ["| Check | Result | CI gate |", "| --- | --- | --- |",
          f"| Tool selection (build set) | {t_ok}/{t_n} | 95% |",
          f"| Tool selection (held-out, never tuned) | {h_ok}/{h_n} | reported |",
          f"| Answers grounded in tool results (incl. every department and flagged group) | {g_ok}/{g_n} | 100% |",
          f"| Tampered answers caught | {c_ok}/{c_n} | 100% |",
          f"| Claims: adjusted gap and its CI under 5%; total-pay gap above base gap; fix under 0.1% of payroll | "
          f"{claim['adjusted_gap']:.2f}% (CI to {claim['adjusted_ci_high']:.2f}%); {claim['total_pay_gap_ft']:.1f}% vs "
          f"{claim['base_gap_ft']:.1f}%; {claim['remediation_pct_payroll']:.3f}% | all three |"]
    md.append(f"\n{collisions} alterations that produced another legitimate value from the tool results were skipped "
              "(a number-matching check cannot detect them).")
    if ho_misses:
        md.append("\nHeld-out misses (left unfixed so the score stays honest):\n" + "\n".join(f"- {x}" for x in ho_misses))
    (ROOT / "evals" / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    for x in misses:
        print("  MISS", x)
    print("PASSED" if passed else "FAILED")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
