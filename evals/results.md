| Check | Result | CI gate |
| --- | --- | --- |
| Tool selection (build set) | 42/42 | 95% |
| Tool selection (held-out, never tuned) | 14/15 | reported |
| Answers grounded in tool results (incl. every department and flagged group) | 129/129 | 100% |
| Tampered answers caught | 1604/1604 | 100% |
| Claims: adjusted gap and its CI under 5%; total-pay gap above base gap; fix under 0.1% of payroll | 0.51% (CI to 1.00%); 5.1% vs -2.2%; 0.087% | all three |

428 alterations that produced another legitimate value from the tool results were skipped (a number-matching check cannot detect them).

Held-out misses (left unfixed so the score stays honest):
- We have $800k set aside. Is that enough? -> expected remediation_budget {'budget': 800000.0}, got {'tool': 'overview', 'args': {}}
