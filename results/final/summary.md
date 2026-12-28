| Agent | Score (95% interval) | Runs | Finished | Turns | Minutes | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% (19.8% to 46.9%) | 84 | 100% | 71 | 8.9 | $0.09 |
| firstfault | 72.6% (57.7% to 86.3%) | 84 | 95% | 64 | 7.4 | $0.09 |

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% | +39.8 (+23.1 to +56.2) | 14.2% | +77.4 (+56.2 to +92.7) | 40.3% | +24.7 (+6.9 to +43.9) |
| firstfault | 72.6% |  | 91.7% |  | 65.0% |  |

| Incident | baseline | firstfault |
| --- | --- | --- |
| Scenario-11 | 17% | 100% |
| Scenario-12 | 22% | 33% |
| Scenario-17 | 0% | 100% |
| Scenario-18 | 0% | 100% |
| Scenario-19 | 56% | 100% |
| Scenario-2 | 8% | 100% |
| Scenario-20 | 100% | 100% |
| Scenario-23 | 100% | 100% |
| Scenario-25 | 0% | 100% |
| Scenario-26 | 0% | 0% |
| Scenario-27 | 0% | 0% |
| Scenario-29 | 0% | 67% |
| Scenario-3 | 0% | 0% |
| Scenario-31 | 17% | 0% |
| Scenario-33 | 50% | 50% |
| Scenario-34 | 100% | 100% |
| Scenario-35 | 33% | 100% |
| Scenario-38 | 0% | 33% |
| Scenario-4 | 33% | 100% |
| Scenario-40 | 100% | 50% |
| Scenario-5 | 17% | 100% |
| Scenario-6 | 17% | 100% |
| Scenario-7 | 0% | 100% |
| Scenario-8 | 0% | 100% |
| Scenario-80 | 22% | 0% |
| Scenario-81 | 100% | 100% |
| Scenario-83 | 50% | 100% |
| Scenario-91 | 78% | 100% |

Matcher check: 209 of 220 names agree with the ground truth's patterns. With all others counted as wrong:

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% | +27.9 (+12.9 to +43.3) | 14.2% | +77.4 (+56.2 to +92.7) | 40.3% | +8.1 (-3.1 to +19.7) |
| firstfault | 60.7% |  | 91.7% |  | 48.3% |  |
