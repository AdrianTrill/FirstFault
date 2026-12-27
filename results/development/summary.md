| Agent | Score (95% interval) | Runs | Finished | Turns | Minutes | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 30.1% (8.3% to 55.1%) | 36 | 100% | 68 | 7.8 | $0.09 |
| tools-only | 56.5% (33.8% to 79.6%) | 36 | 100% | 56 | 5.8 | $0.07 |
| with-timeline | 52.5% (29.9% to 75.5%) | 36 | 100% | 60 | 6.1 | $0.07 |
| with-rule | 73.6% (48.6% to 97.2%) | 36 | 100% | 54 | 5.6 | $0.06 |
| firstfault | 73.6% (51.4% to 93.1%) | 36 | 100% | 60 | 5.8 | $0.08 |
| with-steps | 44.4% (19.4% to 72.2%) | 36 | 94% | 67 | 6.8 | $0.09 |

FirstFault minus the standard agent, paired by incident: 43.5% (18.5% to 69.4%)

| Incidents | Number | baseline | firstfault | Difference (95% interval) |
| --- | --- | --- | --- | --- |
| Rule about edits applies | 5 | 8.9% | 76.7% | 67.8% (26.7% to 96.7%) |
| All others | 7 | 45.2% | 71.4% | 26.2% (0.0% to 57.1%) |

| What each part adds | Score |
| --- | --- |
| Standard agent | 30.1% |
| FirstFault's tools, in one conversation | 56.5% |
| + timeline | 52.5% |
| + rule about edits | 73.6% |
| + suspects listed, all named | 60.7% |
| + each suspect tested | 73.6% |
| + symptoms dropped = FirstFault | 73.6% |
| FirstFault without the rule about edits | 44.4% |

| Incident | baseline | tools-only | with-timeline | with-rule | firstfault | with-steps |
| --- | --- | --- | --- | --- | --- | --- |
| Scenario-1 | 44% | 17% | 33% | 0% | 33% | 0% |
| Scenario-102 | 0% | 0% | 0% | 0% | 0% | 0% |
| Scenario-105 | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-13 | 0% | 50% | 17% | 100% | 100% | 0% |
| Scenario-14 | 0% | 22% | 22% | 100% | 100% | 0% |
| Scenario-15 | 0% | 22% | 17% | 83% | 83% | 0% |
| Scenario-16 | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-21 | 0% | 100% | 100% | 100% | 100% | 100% |
| Scenario-22 | 17% | 100% | 100% | 100% | 100% | 100% |
| Scenario-24 | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-37 | 0% | 0% | 8% | 0% | 0% | 0% |
| Scenario-9 | 0% | 67% | 33% | 100% | 67% | 33% |

Matcher check: 291 of 291 names agree with the ground truth's patterns.

Worst case, with unconfirmed matches counted as wrong: 43.5% (18.5% to 69.4%) overall, 26.2% (0.0% to 57.1%) where the rule about edits doesn't apply.
