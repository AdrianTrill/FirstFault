| Agent | Score (95% interval) | Runs | Finished | Turns | Minutes | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% (19.8% to 46.9%) | 84 | 100% | 71 | 8.9 | $0.09 |
| baseline-with-rule | 69.6% (56.2% to 81.9%) | 84 | 100% | 71 | 9.4 | $0.09 |
| with-rule | 79.6% (66.1% to 91.5%) | 84 | 100% | 60 | 5.3 | $0.07 |
| firstfault | 72.6% (57.7% to 86.3%) | 84 | 95% | 64 | 7.4 | $0.09 |

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% | +39.8 (+23.1 to +56.2) | 14.2% | +77.4 (+56.2 to +92.7) | 40.3% | +24.7 (+6.9 to +43.9) |
| baseline-with-rule | 69.6% | +3.0 (-6.3 to +11.7) | 100.0% | -8.3 (-25.0 to +0.0) | 57.5% | +7.5 (-3.3 to +18.1) |
| with-rule | 79.6% | -6.9 (-13.1 to -2.2) | 100.0% | -8.3 (-25.0 to +0.0) | 71.4% | -6.4 (-12.8 to -1.7) |
| firstfault | 72.6% |  | 91.7% |  | 65.0% |  |

| What FirstFault's lead is made of | Points |
| --- | --- |
| The rule about edits | +36.8 (+21.5 to +51.9) |
| Tools, timeline and other instructions | +9.9 (+3.2 to +17.7) |
| The four separate steps | -6.9 (-13.1 to -2.2) |

| Version | Score |
| --- | --- |
| Standard agent | 32.8% |
| Standard agent, given the rule about edits | 69.6% |
| One conversation with tools, timeline and rule | 79.6% |
| FirstFault, had it named every suspect it listed | 57.0% |
| FirstFault, had it named every suspect that passed its test | 68.3% |
| FirstFault, with its four steps | 72.6% |

| Incident | baseline | baseline-with-rule | with-rule | firstfault |
| --- | --- | --- | --- | --- |
| Scenario-11 | 17% | 100% | 100% | 100% |
| Scenario-12 | 22% | 100% | 100% | 33% |
| Scenario-17 | 0% | 67% | 100% | 100% |
| Scenario-18 | 0% | 67% | 100% | 100% |
| Scenario-19 | 56% | 100% | 100% | 100% |
| Scenario-2 | 8% | 100% | 100% | 100% |
| Scenario-20 | 100% | 83% | 100% | 100% |
| Scenario-23 | 100% | 100% | 100% | 100% |
| Scenario-25 | 0% | 67% | 100% | 100% |
| Scenario-26 | 0% | 0% | 0% | 0% |
| Scenario-27 | 0% | 0% | 0% | 0% |
| Scenario-29 | 0% | 33% | 100% | 67% |
| Scenario-3 | 0% | 0% | 0% | 0% |
| Scenario-31 | 17% | 17% | 33% | 0% |
| Scenario-33 | 50% | 50% | 50% | 50% |
| Scenario-34 | 100% | 67% | 100% | 100% |
| Scenario-35 | 33% | 100% | 100% | 100% |
| Scenario-38 | 0% | 44% | 33% | 33% |
| Scenario-4 | 33% | 100% | 100% | 100% |
| Scenario-40 | 100% | 100% | 78% | 50% |
| Scenario-5 | 17% | 100% | 100% | 100% |
| Scenario-6 | 17% | 100% | 100% | 100% |
| Scenario-7 | 0% | 100% | 100% | 100% |
| Scenario-8 | 0% | 100% | 100% | 100% |
| Scenario-80 | 22% | 28% | 33% | 0% |
| Scenario-81 | 100% | 100% | 100% | 100% |
| Scenario-83 | 50% | 83% | 100% | 100% |
| Scenario-91 | 78% | 44% | 100% | 100% |

Matcher check: 409 of 434 names agree with the ground truth's patterns. With all others counted as wrong:

| Agent | All incidents | FirstFault's lead | Rule about edits applies | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% | +27.9 (+12.9 to +43.3) | 14.2% | +77.4 (+56.2 to +92.7) | 40.3% | +8.1 (-3.1 to +19.7) |
| baseline-with-rule | 64.5% | -3.8 (-12.5 to +4.4) | 100.0% | -8.3 (-25.0 to +0.0) | 50.3% | -1.9 (-11.9 to +8.1) |
| with-rule | 71.2% | -10.5 (-18.7 to -3.6) | 100.0% | -8.3 (-25.0 to +0.0) | 59.7% | -11.4 (-20.0 to -3.3) |
| firstfault | 60.7% |  | 91.7% |  | 48.3% |  |

## Without the benchmark's flawed answers

In 13 of 28 incidents, the expected answer doesn't fit the recorded data. Code finds them, without looking at any score:

| Incident | Flaw | What the data shows |
| --- | --- | --- |
| Scenario-11 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:48:46 |
| Scenario-12 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:48:35 |
| Scenario-2 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:46:18 |
| Scenario-26 | not recorded | no HttpChaos was recorded |
| Scenario-27 | not recorded | no Schedule was recorded |
| Scenario-3 | not recorded | no edit of flagd-config was recorded |
| Scenario-31 | no effect | frontend-block-all-ports allows all traffic |
| Scenario-33 | incomplete | cart got the same edit as ad, spec.template.spec.nodeSelector.kubernetes.io/hostname=invalid-node |
| Scenario-4 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:48:20 |
| Scenario-5 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:47:32 |
| Scenario-6 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:47:47 |
| Scenario-7 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:48:25 |
| Scenario-8 | never loaded | flagd copies flagd-config only when it starts, and it didn't restart after the edit at 17:47:49 |

| Agent | All incidents | FirstFault's lead | Answer doesn't fit the data | FirstFault's lead | Answer fits the data | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 32.8% | +39.8 (+23.1 to +56.2) | 13.9% | +46.4 (+21.8 to +70.5) | 49.3% | +34.1 (+11.1 to +56.7) |
| baseline-with-rule | 69.6% | +3.0 (-6.3 to +11.7) | 66.7% | -6.4 (-17.9 to +0.0) | 72.2% | +11.1 (-3.0 to +24.1) |
| with-rule | 79.6% | -6.9 (-13.1 to -2.2) | 67.9% | -7.7 (-20.5 to +0.0) | 89.6% | -6.3 (-13.0 to +0.0) |
| firstfault | 72.6% |  | 60.3% |  | 83.3% |  |

The same, if the restarted services were the answer where a flag never loaded:

| Agent | All incidents | FirstFault's lead | Corrected answers | FirstFault's lead | All others | FirstFault's lead |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 50.1% | -3.7 (-25.5 to +18.5) | 74.7% | -74.7 (-89.6 to -58.0) | 40.3% | +24.7 (+6.9 to +43.9) |
| baseline-with-rule | 41.1% | +5.4 (-2.4 to +12.9) | 0.0% | +0.0 (+0.0 to +0.0) | 57.5% | +7.5 (-3.3 to +18.1) |
| with-rule | 51.0% | -4.6 (-9.1 to -1.0) | 0.0% | +0.0 (+0.0 to +0.0) | 71.4% | -6.4 (-12.8 to -1.7) |
| firstfault | 46.4% |  | 0.0% |  | 65.0% |  |
