| Agent | Score (95% interval) | Runs | Finished | Turns | Minutes | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 30.1% (8.3% to 55.1%) | 36 | 100% | 68 | 7.8 | $0.09 |
| tools-only | 56.5% (33.8% to 79.6%) | 36 | 100% | 56 | 5.8 | $0.07 |
| with-timeline | 52.5% (29.9% to 75.5%) | 36 | 100% | 60 | 6.1 | $0.07 |
| with-rule | 73.6% (48.6% to 97.2%) | 36 | 100% | 54 | 5.6 | $0.06 |
| firstfault | 73.6% (51.4% to 93.1%) | 36 | 100% | 60 | 5.8 | $0.08 |
| with-steps | 44.4% (19.4% to 72.2%) | 36 | 94% | 67 | 6.8 | $0.09 |
| firstfault-2 | 75.0% (50.0% to 100.0%) | 36 | 97% | 60 | 6.8 | $0.08 |

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 30.1% | +43.5 (+18.5 to +69.4) | 8.9% | +67.8 (+26.7 to +96.7) | 45.2% | +26.2 (+0.0 to +57.1) |
| tools-only | 56.5% | +17.1 (+2.8 to +33.8) | 35.6% | +41.1 (+15.6 to +65.6) | 71.4% | +0.0 (+0.0 to +0.0) |
| with-timeline | 52.5% | +21.1 (+4.2 to +41.0) | 24.4% | +52.2 (+22.2 to +77.8) | 72.6% | -1.2 (-3.6 to +0.0) |
| with-rule | 73.6% | +0.0 (-8.3 to +8.3) | 76.7% | +0.0 (-20.0 to +20.0) | 71.4% | +0.0 (+0.0 to +0.0) |
| firstfault | 73.6% |  | 76.7% |  | 71.4% |  |
| with-steps | 44.4% | +29.2 (+8.3 to +52.8) | 6.7% | +70.0 (+43.3 to +96.7) | 71.4% | +0.0 (+0.0 to +0.0) |
| firstfault-2 | 75.0% | -1.4 (-9.7 to +6.9) | 80.0% | -3.3 (-20.0 to +16.7) | 71.4% | +0.0 (+0.0 to +0.0) |

| Version | Score |
| --- | --- |
| Standard agent | 30.1% |
| One conversation with FirstFault's tools | 56.5% |
| One conversation with tools and timeline | 52.5% |
| One conversation with tools, timeline and rule | 73.6% |
| FirstFault, had it named every suspect it listed | 60.7% |
| FirstFault, had it named every suspect that passed its test | 73.6% |
| FirstFault, with its four steps | 73.6% |
| FirstFault without the rule about edits | 44.4% |
| FirstFault 2, a checklist in one conversation | 75.0% |

| Incident | baseline | tools-only | with-timeline | with-rule | firstfault | with-steps | firstfault-2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Scenario-1 | 44% | 17% | 33% | 0% | 33% | 0% | 0% |
| Scenario-102 | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| Scenario-105 | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-13 | 0% | 50% | 17% | 100% | 100% | 0% | 100% |
| Scenario-14 | 0% | 22% | 22% | 100% | 100% | 0% | 100% |
| Scenario-15 | 0% | 22% | 17% | 83% | 83% | 0% | 100% |
| Scenario-16 | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-21 | 0% | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-22 | 17% | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-24 | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Scenario-37 | 0% | 0% | 8% | 0% | 0% | 0% | 0% |
| Scenario-9 | 0% | 67% | 33% | 100% | 67% | 33% | 100% |

Matcher check: 331 of 331 names agree with the ground truth's patterns. With all others counted as wrong:

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 30.1% | +43.5 (+18.5 to +69.4) | 8.9% | +67.8 (+26.7 to +96.7) | 45.2% | +26.2 (+0.0 to +57.1) |
| tools-only | 56.5% | +17.1 (+2.8 to +33.8) | 35.6% | +41.1 (+15.6 to +65.6) | 71.4% | +0.0 (+0.0 to +0.0) |
| with-timeline | 52.5% | +21.1 (+4.2 to +41.0) | 24.4% | +52.2 (+22.2 to +77.8) | 72.6% | -1.2 (-3.6 to +0.0) |
| with-rule | 73.6% | +0.0 (-8.3 to +8.3) | 76.7% | +0.0 (-20.0 to +20.0) | 71.4% | +0.0 (+0.0 to +0.0) |
| firstfault | 73.6% |  | 76.7% |  | 71.4% |  |
| with-steps | 44.4% | +29.2 (+8.3 to +52.8) | 6.7% | +70.0 (+43.3 to +96.7) | 71.4% | +0.0 (+0.0 to +0.0) |
| firstfault-2 | 75.0% | -1.4 (-9.7 to +6.9) | 80.0% | -3.3 (-20.0 to +16.7) | 71.4% | +0.0 (+0.0 to +0.0) |

## The 28 incidents of the final test, played again

FirstFault 2 was built after the answers to these incidents were known, so this is not a fair test.
The other agents' runs are from the final test.

| Agent | Score (95% interval) | Runs | Finished | Turns | Minutes | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% (19.8% to 46.9%) | 84 | 100% | 71 | 8.9 | $0.09 |
| with-rule | 79.6% (66.1% to 91.5%) | 84 | 100% | 60 | 5.3 | $0.07 |
| firstfault | 72.6% (57.7% to 86.3%) | 84 | 95% | 64 | 7.4 | $0.09 |
| firstfault-2 | 77.1% (63.1% to 89.9%) | 84 | 100% | 65 | 8.2 | $0.08 |

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% | +39.8 (+23.1 to +56.2) | 14.2% | +77.4 (+56.2 to +92.7) | 40.3% | +24.7 (+6.9 to +43.9) |
| with-rule | 79.6% | -6.9 (-13.1 to -2.2) | 100.0% | -8.3 (-25.0 to +0.0) | 71.4% | -6.4 (-12.8 to -1.7) |
| firstfault | 72.6% |  | 91.7% |  | 65.0% |  |
| firstfault-2 | 77.1% | -4.5 (-11.9 to +2.1) | 100.0% | -8.3 (-25.0 to +0.0) | 67.9% | -2.9 (-10.8 to +4.6) |

| Version | Score |
| --- | --- |
| Standard agent | 32.8% |
| One conversation with tools, timeline and rule | 79.6% |
| FirstFault, had it named every suspect it listed | 57.0% |
| FirstFault, had it named every suspect that passed its test | 68.3% |
| FirstFault, with its four steps | 72.6% |
| FirstFault 2, a checklist in one conversation | 77.1% |

| Incident | baseline | with-rule | firstfault | firstfault-2 |
| --- | --- | --- | --- | --- |
| Scenario-11 | 17% | 100% | 100% | 100% |
| Scenario-12 | 22% | 100% | 33% | 100% |
| Scenario-17 | 0% | 100% | 100% | 100% |
| Scenario-18 | 0% | 100% | 100% | 100% |
| Scenario-19 | 56% | 100% | 100% | 75% |
| Scenario-2 | 8% | 100% | 100% | 100% |
| Scenario-20 | 100% | 100% | 100% | 100% |
| Scenario-23 | 100% | 100% | 100% | 100% |
| Scenario-25 | 0% | 100% | 100% | 100% |
| Scenario-26 | 0% | 0% | 0% | 0% |
| Scenario-27 | 0% | 0% | 0% | 0% |
| Scenario-29 | 0% | 100% | 67% | 100% |
| Scenario-3 | 0% | 0% | 0% | 0% |
| Scenario-31 | 17% | 33% | 0% | 0% |
| Scenario-33 | 50% | 50% | 50% | 50% |
| Scenario-34 | 100% | 100% | 100% | 100% |
| Scenario-35 | 33% | 100% | 100% | 67% |
| Scenario-38 | 0% | 33% | 33% | 33% |
| Scenario-4 | 33% | 100% | 100% | 100% |
| Scenario-40 | 100% | 78% | 50% | 100% |
| Scenario-5 | 17% | 100% | 100% | 100% |
| Scenario-6 | 17% | 100% | 100% | 100% |
| Scenario-7 | 0% | 100% | 100% | 100% |
| Scenario-8 | 0% | 100% | 100% | 100% |
| Scenario-80 | 22% | 33% | 0% | 33% |
| Scenario-81 | 100% | 100% | 100% | 100% |
| Scenario-83 | 50% | 100% | 100% | 100% |
| Scenario-91 | 78% | 100% | 100% | 100% |

Matcher check: 411 of 441 names agree with the ground truth's patterns. With all others counted as wrong:

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% | +27.9 (+12.9 to +43.3) | 14.2% | +77.4 (+56.2 to +92.7) | 40.3% | +8.1 (-3.1 to +19.7) |
| with-rule | 71.2% | -10.5 (-18.7 to -3.6) | 100.0% | -8.3 (-25.0 to +0.0) | 59.7% | -11.4 (-20.0 to -3.3) |
| firstfault | 60.7% |  | 91.7% |  | 48.3% |  |
| firstfault-2 | 67.0% | -6.2 (-15.5 to +2.1) | 100.0% | -8.3 (-25.0 to +0.0) | 53.8% | -5.4 (-16.2 to +5.0) |
