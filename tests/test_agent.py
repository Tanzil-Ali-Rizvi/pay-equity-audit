import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from payequity import agent, tools  # noqa: E402


def test_resolvers():
    assert tools.resolve_group("police grade 15") == "POL | 15"
    assert tools.resolve_group("LIB 24") == "LIB | 24"
    assert tools.resolve_department("How is the Sheriff doing?") == "SHF"


def test_planner_routes():
    assert agent.plan("Is our pay fair?")[0]["tool"] == "overview"
    assert agent.plan("Does it fit a $1 million budget?")[0] == {"tool": "remediation_budget", "args": {"budget": 1_000_000.0}}
    assert agent.plan("How does Goldman Sachs do in the UK?")[0]["tool"] == "uk_benchmark"


def test_answers_are_grounded_and_tamper_is_caught():
    a = agent.ask("Which groups need adjusting?")
    assert a.grounded and "$656,090" in a.text
    assert agent.check_grounding(a.text.replace("$656,090", "$700,000"), a.results)


def test_budget_tool_matches_headline():
    r = tools.remediation_budget(800_000)
    assert r["total_cost"] == 949336 and r["fits"] is False and r["headroom"] == -149336
