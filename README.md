# FirstFault

**When a cluster breaks, everything looks guilty. FirstFault finds what broke first.**

It is an AI agent that finds the root cause of Kubernetes incidents. Plain code gathers the facts, the model only interprets them, and every answer cites the rows that support it. It was measured on two public benchmarks, one of which [turned out to be partly wrong](#what-is-wrong-with-some-of-the-answers), and twice against HolmesGPT, [which stayed ahead](#the-rematch-with-holmesgpt). It works on your own cluster, and only ever reads it.

[Play an investigation](https://adriantrill.github.io/FirstFault/#play) · [Watch the film](https://adriantrill.github.io/FirstFault/#film) (98 seconds, with sound) · [See the page it makes](https://adriantrill.github.io/FirstFault/example.html) · [Read the results](#results-on-itbench-aa)

[![CI](https://github.com/AdrianTrill/FirstFault/actions/workflows/ci.yml/badge.svg)](https://github.com/AdrianTrill/FirstFault/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/firstfault)](https://pypi.org/project/firstfault/)

[![FirstFault works through one incident: it collects facts, lists suspects, says what became of each, and names a CPU stress test as the root cause.](docs/replay.gif)](https://adriantrill.github.io/FirstFault/#play)

## Try it in a minute

With [uv](https://docs.astral.sh/uv/) installed, this needs no cluster and no API key:

```sh
uvx --python 3.12 firstfault demo
```

It makes up the outage of a small shop, investigates it, and opens [this page](https://adriantrill.github.io/FirstFault/example.html) in your browser. Only the model's answers are a recording, taken from a real run. The 37,736 rows of data are made up on the spot, and every query and every check really runs. The first start downloads about 130 MB, and Python 3.12 if you don't have it.

[<img src="web/src/assets/page.png" width="840" alt="The page of an investigation. It names payment as the root cause, shows that its BANK_URL was changed from port 8080 to 8081, suggests to change it back, and draws how the failure reached checkout and web. The other suspects are marked as symptom or unrelated.">](https://adriantrill.github.io/FirstFault/example.html)

## What came out

ITBench-AA is a public benchmark of Kubernetes incidents that comes with its own standard agent. Both agents used the same model, on 28 incidents that stayed locked until the code was frozen. This is where FirstFault's lead comes from:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/lead-dark.svg">
  <img src="docs/lead-light.svg" width="840" alt="The standard agent scores 32.8%. One rule about edits adds 36.8 points, FirstFault's tools, timeline and other instructions add 9.9, and its four separate steps cost 6.9. That leaves 72.6%.">
</picture>

- **FirstFault scores 72.6%, the standard agent 32.8%.** But most of that lead is a single rule in the instructions: blame what was edited, not what was restarted. With the same rule, the standard agent scores 69.6%.
- **Part of the benchmark is wrong, and its own agent noticed.** In 8 of the 28 incidents, the expected cause never took effect. The standard agent worked that out in 5 runs, and got 0 points. With these answers corrected, FirstFault's lead is gone. On the 15 incidents whose answers fit the data, it scores 83.3% against 49.3%. [How this was found](#what-is-wrong-with-some-of-the-answers)
- **Better tools help.** SQL, a dependency graph and a timeline add about 10 points and need less time.
- **More steps hurt.** Testing every suspect in a conversation of its own sounded better, but it cost 7 points. So version 2 works in one conversation.
- **A second benchmark ends in a tie.** On [RCAEval](#results-on-rcaeval), every agent with a language model finds every fault. It is too easy to tell them apart.
- **HolmesGPT is better at finding the cause.** FirstFault played against this well-known tool twice. On 47 of HolmesGPT's own test cases, it was 76.6% against 89.4%. On 17 faults of a neutral benchmark, it was 76.5% against 90.2%. The first gap is clear, the second can still be chance. [The first match](#results-against-holmesgpt) · [The rematch](#the-rematch-with-holmesgpt)
- **But FirstFault never touches anything.** HolmesGPT ran 267 commands inside containers. They helped it to find one cause. And once, three runs at the same time crashed a message queue. [What happened](#reading-is-not-the-same-as-touching)

## How it works

```mermaid
flowchart LR
  subgraph code["Plain code"]
    direction TB
    raw["Objects, events, alerts,<br>logs, traces, metrics"] --> db[("Locked<br>DuckDB")]
    db --> facts["Timeline of<br>dated facts"]
    db --> links["Graph of what<br>depends on what"]
  end
  subgraph model["Model"]
    direction TB
    ask["Follows the evidence<br>with SQL and the graph"] --> list["Lists up to<br>five suspects"]
    list --> judge["Says what became<br>of each one"]
  end
  code --> model
  model --> check{"Has it read the<br>rows it cites?"}
  check -- "no: try again" --> model
  check -- yes --> answer["Root cause,<br>evidence, replay"]
```

1. **Code collects the facts.** Each incident is loaded into DuckDB. Plain code lists every change to the cluster field by field, works out calls, errors and latency per minute, and builds a graph of what depends on what.
2. **The model investigates.** It starts from a timeline of these facts, and finds out more with SQL and the graph.
3. **It lists its suspects.** Up to five, including the strongest alternative explanation. It tries to prove each one wrong.
4. **It names the root cause.** It must also say why it dropped every other suspect, and cite rows that it has read and that name the entity. Code checks this and sends the answer back if anything is missing.

All of this is one conversation of at most 100 turns, the same as for the standard agent. In practice, the model does most of its checking before it writes the list. So the checklist doesn't make it more accurate. It makes it say what it ruled out and why.

### Why it's built this way

- **Facts before opinions.** An incident can hold more than a gigabyte of data, which no model can read. Whatever can be computed is computed: which setting changed, when errors jumped, who calls whom. The model starts from a few dozen dated facts instead of raw files.
- **SQL instead of a shell.** The standard agent searches the files with Python. FirstFault asks a database. In one conversation, that takes 5.3 minutes per run instead of 8.9. The database is read-only, can't open files and can't change its own settings, so the model can't reach anything else, such as the benchmark's answers.
- **Evidence that can be checked.** A cited row doesn't prove an answer right. But a person can check it quickly, and an answer without rows is never accepted. In the tests, the model had read every one of the 4,338 rows that it cited. Later, in a quick run, it made two up. Since then, code refuses rows that the model hasn't seen.
- **One conversation instead of a pipeline.** The separate steps looked harmless on the development incidents. Only the locked ones showed their cost: judged on its own, the right suspect was dismissed in 8 runs.
- **Nothing between the agents but their design.** Both run on [Stirrup](https://github.com/ArtificialAnalysis/Stirrup), the benchmark's own framework, with the same model, settings and turn limit. Otherwise, the difference could come from anywhere.

### What each part adds

Measured on the 12 development incidents of ITBench-AA, three runs each. FirstFault was tuned on them.

| Version | Score |
| --- | --- |
| Standard agent | 30.1% |
| FirstFault's tools, in one conversation | 56.5% |
| + timeline | 52.5% |
| + rule about edits | 73.6% |
| + four separate steps = FirstFault | 73.6% |
| + a checklist instead of the steps = FirstFault 2 | 75.0% |

Here the steps looked harmless. Only the locked incidents showed that they cost points.

## Use it on your own cluster

You need `kubectl` and a model behind any OpenAI-compatible API. Set these three as environment variables, or in a file called `.env` in the folder you are in:

```sh
MODEL_BASE_URL=https://your-server.example/v1
MODEL_API_KEY=your-key
MODEL_NAME=your-model
```

Then install it, and say what goes wrong:

```sh
uv tool install --python 3.12 firstfault
firstfault investigate "The shop's home page shows an error" --open
```

It reads the cluster of your current `kubectl` context and changes nothing. The answer appears in the terminal, and `--open` also shows it as a page: what was changed, which suspects were ruled out and why, and how the failure spread. The page is one file that works offline and sends nothing anywhere. Everything is kept in `~/.firstfault`, which only you can read.

In this recording, someone has given the cart service of Google's [demo shop](https://github.com/GoogleCloudPlatform/microservices-demo) a wrong Redis port. FirstFault finds it in about half a minute:

<img src="docs/live.gif" width="640" alt="A terminal: the shop answers with error 500, and FirstFault names the cart service as the root cause, because its Redis port was changed from 6379 to 6380. It also says why three other suspects are not the cause.">

- **It answers in three lines.** They name what fails, in what way, and what made it fail. The evidence, a possible fix and the suspects that it ruled out come after that.
- **It starts from what is wrong.** Before the model asks its first question, code has listed every edit, everything that doesn't work, and all that is known about the objects in question.
- **It waits for the effects.** If something was edited in the last two minutes, it first waits until the effects show. `--no-wait` skips that.
- **It reads every log line of the last hour.** Lines that differ only in numbers and ids are counted together, so one odd line among thousands stands out. If a log can't be read, or not in full, the model is told so.
- **It reads what extensions add,** such as certificates, routes and network pools.
- **It doesn't need a culprit.** If everything works, or if the cause lies outside the cluster, it says so. It also tells you if a name in your question doesn't exist.
- **It knows what was edited.** Kubernetes only shows how things are now. FirstFault rebuilds earlier versions from old replica sets, events and edit records. For some edits, such as those of config maps, only the time is known. To know the old values too, leave `firstfault record` running.
- **It can use more data.** Pass `--prometheus` for metrics and alerts, and `--jaeger` for traces. With metrics, it also tells which containers are throttled or almost out of memory, which pod does the work of all others, which services don't answer a probe, and what changed most in the numbers that your applications keep themselves. With traces, it notices calls that are repeated after they failed.
- **It says how to make sure.** Some things only a running program knows, such as a password that somebody set by hand. FirstFault never runs a command in your containers. If reading isn't enough, it names the command that would settle it.
- **It looks once.** What happens while it thinks isn't in its answer. If a failure has only just begun, ask again a few minutes later.
- **It works with limited access.** Whatever you may not read is left out, and it tells you so. If you can only read some namespaces, name them with `--namespace`.
- **Most answers take one to five minutes.** `--thorough` gives it the benchmark's 100 turns and more thinking.
- **It needs a strong model.** It was developed with DeepSeek V4.1 Flash. A small one on a laptop [isn't good enough yet](#a-small-model-on-a-laptop). If another server refuses a setting, such as the reasoning effort, FirstFault does without it. If your model can't read 262,144 tokens at once, also set `MODEL_CONTEXT_WINDOW`.
- **What the model gets to see.** Objects, events and logs of the last hour. Of secrets, it only takes the public certificates, to see when they expire. Passwords, tokens and keys are hidden wherever a name gives them away: in variables, config files, commands and addresses. Logs are sent as they are, so use a model that you trust with them.

### How it differs from HolmesGPT and K8sGPT

Two much bigger projects help with the same work:

- [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) is also an agent that investigates incidents. It connects to dozens of sources, such as Grafana, Datadog and AWS, and can keep watch around the clock.
- [K8sGPT](https://github.com/k8sgpt-ai/k8sgpt) scans a cluster for known problems with fixed rules. A model explains what the rules found.

FirstFault is small and asks one question: what broke first? It rebuilds what was edited, puts the edits on one timeline with the failures, and has to account for every suspect. And it only reads, while HolmesGPT can also run commands in your containers.

If you want an established tool with many integrations, use HolmesGPT. It also did better in [both](#results-against-holmesgpt) [direct comparisons](#the-rematch-with-holmesgpt). If nothing may touch your cluster, FirstFault is the safer choice. It was never compared with K8sGPT.

## Results on ITBench-AA

[ITBench-AA](https://artificialanalysis.ai/evaluations/itbench-aa) comes with a standard agent. That agent and FirstFault played the 28 locked incidents, three times each. Afterwards, two more agents played them too, to show what the lead is made of. Their [plan](https://github.com/AdrianTrill/FirstFault/releases/tag/frozen-extra) was fixed before their first run.

| Agent | Score | 95% interval | Cause found, of 84 runs | Minutes per run | Cost per run |
| --- | --- | --- | --- | --- | --- |
| Standard agent | 32.8% | 20% to 47% | 39 | 8.9 | $0.09 |
| Standard agent, given FirstFault's rule | 69.6% | 56% to 82% | 64 | 9.4 | $0.09 |
| **FirstFault** | **72.6%** | 58% to 86% | 64 | 7.4 | $0.09 |
| FirstFault's tools and rule, in one conversation | 79.6% | 66% to 92% | 72 | 5.3 | $0.07 |

FirstFault leads the standard agent by 39.8 points. This is where they come from, with 95% intervals paired by incident:

| Part | Points | With doubtful matches as wrong |
| --- | --- | --- |
| The rule about edits | +36.8 (22 to 52) | +31.6 (16 to 47) |
| Tools, timeline and other instructions | +9.9 (3 to 18) | +6.7 (2 to 13) |
| The four separate steps | -6.9 (-13 to -2) | -10.5 (-19 to -4) |
| **Together** | **+39.8 (23 to 56)** | +27.9 (13 to 43) |

- **The rule** says that when a setting is edited and services are restarted within the same minute, the edited object is the root cause, not the services. It was written after seeing what the development answers expect, and [some of these answers are wrong](#what-is-wrong-with-some-of-the-answers). FirstFault is only 3.0 points ahead of a standard agent that has the rule (-6 to 12), which could be chance.
- **The tools** are SQL, a dependency graph and a timeline. Some of their points may come from other instructions, such as to name "the experiment or schedule instead of one of its runs". This comparison was not in the plan.
- **The four steps** tested each suspect in a conversation of its own. In 8 runs, FirstFault dismissed the right suspect that way, and in 2 more a format check refused the whole list. One conversation did at least as well on every incident.

The model is DeepSeek V4.1 Flash (1017) at maximum reasoning effort. It runs on a private server, so the runs were free. The cost is what the same tokens would cost at the median public price. Every run and its score is in [results/final](results/final). Don't compare the scores with the public leaderboard, which also covers 19 private incidents.

### Why one rule matters so much

The rule does two different things:

- **It repeats the benchmark's mistake.** In 8 incidents, the benchmark blames a feature flag that never took effect. The standard agent mostly blames the restarted service instead, and gets no points. With the rule, it blames the flag.
- **It teaches the model to name what was done, not what suffered.** In ten incidents, the cause is a chaos experiment that shows up in the data. The standard agent was wrong in 15 of these 30 runs, but in 14 of them its own explanation blames the experiment. It just names the damaged service as the root cause. With the rule, it was wrong in 7 runs, and FirstFault's tools in one conversation in none.

About 22 of the 39.8 points come from the flags, and 18 from the other incidents:

| Agent | Feature flags (8 incidents) | All others (20) |
| --- | --- | --- |
| Standard agent | 14.2% | 40.3% |
| Standard agent, given the rule | 100.0% | 57.5% |
| FirstFault | 91.7% | 65.0% |
| FirstFault's tools and rule, in one conversation | 100.0% | 71.4% |

### What is wrong with some of the answers

Code compares every expected answer with the recorded data, without looking at any run or score: `uv run firstfault check-answers`. Of the 40 public answers, 17 don't fit. 13 of them are among the 28 locked ones.

| What is wrong | Scenarios |
| --- | --- |
| **The cause never took effect.** Somebody switches on a feature flag, such as "every payment fails". But the flag server copies its settings only when it starts, and it wasn't restarted. The outage came from restarting the service that uses the flag. | 2, 4 to 9, 11 to 15 |
| **The cause was never recorded.** Nothing in the data shows the edit or the experiment that is supposed to be behind it. | 3, 26, 27 |
| **The cause does nothing.** A network policy called `frontend-block-all-ports` has one empty rule, which in Kubernetes [allows all traffic](https://kubernetes.io/docs/concepts/services-networking/network-policies/#allow-all-ingress-traffic). | 31 |
| **Half of the answer is missing.** `cart` got the same broken setting as `ad`, eight seconds later. All agents named both in every run, and got 50%. | 33 |

The standard agent had noticed. In Scenario-7, the flag that makes every payment fail was switched on at 17:48. From 17:54 on, the payment service handled 175 calls, and none failed. The standard agent wrote:

> A concurrent flagd-config ConfigMap edit (paymentFailure defaultVariant off->100%) had no runtime effect (flagd was not restarted and all charges succeed from 17:50 onward), so it is not a cause of the observed failures.

It got 0 points, because the benchmark expects `flagd-config`. This happened in 13 of its 36 runs on these 12 incidents. In some runs, FirstFault noticed too, but its rule made it blame the flag anyway.

The mistake came with [a change to the benchmark's scenarios](https://github.com/itbench-hub/ITBench-Scenarios/commit/502ada9aceed04889dbdb60d28a71fe63878f8cf) in October 2025. Since then, only the services that use a flag are restarted, not the flag server. The incidents were recorded in December.

This is what it leaves of the lead:

| Incidents | Standard agent | FirstFault | Lead |
| --- | --- | --- | --- |
| All 28, as scored | 32.8% | 72.6% | +39.8 (23 to 56) |
| All 28, with the restarted services as the answer to the 8 flags | 50.1% | 46.4% | -3.7 (-25 to 18) |
| Only the 15 whose answers fit the data | 49.3% | 83.3% | +34.1 (11 to 57) |

FirstFault's rule was learned from the benchmark's answers, so it learned their mistake too. With the mistake corrected, the lead is gone. Where the answers fit the data, it is almost as large as before. This comparison was made after the results were known, and on your own cluster FirstFault works without the rule.

Three more things are off. They aren't counted above:

- **The traces are cut off.** In 24 of the 40 incidents, their file has an exact multiple of 10,000 rows. In 23 of them, it ends before the fault begins, so no agent can see the failure in the traces.
- **Two names can hardly be matched.** Scenario-29 expects a name that isn't in the data, and Scenario-38 has a name pattern that isn't valid.
- **One answer contradicts the prompt.** Scenario-102 expects the namespace, but the official prompt's own example says to name the resource quota. Both agents name the quota and score 0.

The [flags](https://github.com/itbench-hub/ITBench/issues/1735) and the [traces](https://github.com/itbench-hub/ITBench/issues/1736) are reported to ITBench, and [all 17](https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA/discussions/3) to Artificial Analysis. Others had already reported [Scenario-31](https://github.com/itbench-hub/ITBench/issues/1339) and [Scenario-33](https://github.com/itbench-hub/ITBench/issues/1657).

### FirstFault 2

Version 2 has no separate steps. It works through a checklist in one conversation, says why it ruled out each suspect, and always ends with at least its best lead. On the same incidents it scores 77.1%, and it loses the right suspect in 4 runs instead of 10. But it was built after seeing these incidents, so that isn't a fair test. The [second benchmark](#results-on-rcaeval) is.

### How far to trust the answer matcher

A model decides whether a named entity is one of the expected ones. As a check, every match is compared with the name patterns in the answer files. 409 of 434 agree. The model accepted the other 25: 11 for FirstFault, 9 for the version with one conversation and 5 for the standard agent with the rule. Most are clearly right, such as an experiment with exactly the expected name, but a few are debatable. The last column of the table about the lead counts all 25 as wrong.

### Where it fails

- **Nothing to find (9 runs of every agent).** In Scenario-3, Scenario-26 and Scenario-27, the expected cause isn't in the recorded data.
- **The expected answer is wrong (5 runs of FirstFault, 2 of the version with one conversation).** These are Scenario-12 and Scenario-31, see [above](#what-is-wrong-with-some-of-the-answers).
- **Dismissed by its own test (4 runs of FirstFault).** Three are Scenario-80, a network fault between two services.
- **The victim instead of the cause (1 run each).** In Scenario-38, both named the Kafka deployment that had far too many replicas, not the autoscaler that had added them.
- **Rejected by the matcher (1 run of FirstFault).** In Scenario-29, it refused a name that it accepted in another run.

The version with one conversation also loses points by naming too much. In Scenario-38, Scenario-40 and Scenario-80, it adds a second, unrelated problem to the right cause.

## Results on RCAEval

[RCAEval](https://github.com/phamquiluan/RCAEval) injects faults into two other applications and asks in which service they started. It has metrics, logs and traces, but no Kubernetes objects and no edits, so the rule isn't used here. FirstFault 2 was frozen first. Then it played 108 cases that had stayed locked until then, once each. The [plan](https://github.com/AdrianTrill/FirstFault/releases/tag/frozen-rcaeval-opponents) was fixed before any of them was played.

| Agent | First answer right | 95% interval | Minutes per case | Cost per case |
| --- | --- | --- | --- | --- |
| BARO, without a language model | 38.0% | 29% to 48% | 0.1 | $0.00 |
| One simple rule, without a language model | 63.9% | 54% to 73% | 0.0 | $0.00 |
| ITBench-AA's standard agent | 100% | 97% to 100% | 4.6 | $0.04 |
| RCAEval's own agent | 100% | 97% to 100% | 3.7 | $0.03 |
| FirstFault 2 | 100% | 97% to 100% | 5.5 | $0.04 |

- **What this shows.** FirstFault 2 also works on other applications and without Kubernetes data. It doesn't show that FirstFault 2 is better. FirstFault 2 was also the slowest of the three.
- **Why it is a tie.** The cases are easy. Every agent is told when the fault began, and usually one service's numbers jump at that moment. Naming the service whose CPU, memory, disk or sockets grew most is already right in 64% of the cases. This simple rule was added after the test, to check how hard the cases are.
- **Is the answer hidden in the data?** No trace of it was found. The cases are numbered, the candidates are sorted by name, and no column or log mentions an experiment. In some runs, the model recognised the public dataset and recalled what kinds of faults it contains. No run was found that recalled an answer, but that can't be ruled out.

The agents with a language model all use the one from above, with the same settings and at most 100 turns. Names are compared exactly, so no model judges the answers, and RCAEval's own evaluator agrees on every case. Its second measure, Avg@5, shows the same picture. Every run is in [results/rcaeval/final](results/rcaeval/final).

## Results against HolmesGPT

HolmesGPT comes with 294 test cases of its own. Each one is a script that breaks something in a cluster, a question, and what a right answer must contain. 47 of them need nothing but a cluster and ask what is wrong, or why. [This list](src/firstfault/holmes/cases.json) gives a reason for every case that was left out.

FirstFault 0.1.0 is the program as it was published, with the workflow of FirstFault 2 and without the rule about edits. Both tools used the same model with the same settings. On every broken cluster, they played at the same time, three runs each. An answer passes if it contains everything that HolmesGPT's makers expect. The [plan](https://github.com/AdrianTrill/FirstFault/releases/tag/frozen-holmesgpt-3) was fixed before the first run.

| Tool | Passed | 95% interval | Solved in all 3 runs | Seconds | Model calls | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| **HolmesGPT 0.50.0** | **89.4%** | 82% to 96% | 40 of 47 | 71 | 6 | $0.005 |
| FirstFault 0.1.0 | 76.6% | 65% to 87% | 32 of 47 | 109 | 21 | $0.015 |

HolmesGPT is 12.8 points ahead (3 to 23), and it is faster and cheaper. On the 41 cases in which only the cause is graded, it is 91.1% against 78.9%. In the other 6, the wording counts too, such as how sure the answer sounds. There it is 77.8% against 61.1%.

Every run, with its answer and the judge's votes, is in [results/holmesgpt](results/holmesgpt). The folder `firstfault-next` holds the release candidate from [below](#what-version-02-does-better).

### Why FirstFault lost

FirstFault failed 33 of its 141 runs:

| Runs | Reason |
| --- | --- |
| 17 | It read only the newest 3,000 lines of each log. In six cases, the log had up to 40,000, and the lines that mattered were older. |
| 4 | It named the cause but not how to fix it, and the case asks for both. |
| 3 | Asked about one namespace, it also reported a problem in another one. |
| 3 | It stated as certain what it couldn't know, such as which of two passwords is right. HolmesGPT did too. |
| 2 | It didn't say that the name in the question doesn't exist, and that it looked at a similar one. |
| 2 | It noticed that a script had made up the logs, and declared that nothing is wrong. |
| 2 | It blamed a healthy workload, and it didn't say which logs it had read (one run each). |

The match also showed why it was slow. In 25 of the 141 runs, the model sent its answer in the wrong form. FirstFault refused it without saying why, so the model tried the same again: 226 times in total. Four runs used up all their turns that way.

### What version 0.2 does better

It reads every line of the last hour, points out rare errors, and tells the model what is wrong with an answer. It can also say that nothing is broken. On the same 47 cases:

| Version | Passed | 95% interval | Solved in all 3 runs | Seconds | Model calls | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| Release candidate, 0.2.0rc1 | 84.4% | 74% to 94% | 38 of 47 | 75 | 17 | $0.012 |
| **FirstFault 0.2.0** | **93.6%** | 88% to 99% | 41 of 47 | 86 | 21 | $0.016 |
| **FirstFault 0.3.0** | **92.9%** | 87% to 98% | 40 of 47 | 59 | 9 | $0.013 |

**This is no fair comparison with HolmesGPT,** because all three versions were made after seeing answers to these cases. It only shows that the known mistakes are fixed. Which tool is better takes cases that FirstFault has never seen, as in [the rematch](#the-rematch-with-holmesgpt).

- **The release candidate** played in the same match, right after the other two. In 10 of its 22 failed runs, it had found the error in the logs, but dismissed it because a script had written it. That is true, because these are tests, but it is not what the cases expect. The same happened in 4 of HolmesGPT's 15 failed runs.
- **Version 0.2.0** was measured later. The same scripts broke clusters on GitHub's computers, FirstFault saved what it reads there, and the model investigated each copy three times. [Any new version can be measured like this](#measure-a-new-version). It is told to treat a drill like a real outage, and to add that it looks staged. In 3 of its 9 failed runs, it still dismissed the error.
- **Version 0.3.0** was measured in the same way. It is as good, but needs fewer than half of the model calls.

Version 0.2.0 has a few more changes:

- It suggests a fix, and says that nobody has tried it.
- It says how much it read, and from when to when.
- It stays with what you asked about.
- It also reads permissions, service accounts and storage classes. Before, it could claim that a role doesn't exist without having looked.

### How far to trust this

- **It is HolmesGPT's home ground.** Its makers wrote these cases and use them to improve it. FirstFault 0.1.0 had never seen them.
- **It is one model.** With another one, both tools could do better or worse. In HolmesGPT's [own tests](https://github.com/HolmesGPT/holmesgpt/blob/0.50.0/docs/development/evaluations/history/results_20261028_100941.md), its score on 22 cases ranges from 68% to 100%, depending on the model.
- **A model is the judge.** It uses HolmesGPT's own prompt, word for word, but DeepSeek instead of GPT-4.1, and three votes per answer. As a check, another model read all 423 answers of the match, without being told which tool wrote them. It agrees with 394 verdicts. In the other 29, it is stricter, and 26 of them are FirstFault's. By [that reading](results/holmesgpt/second-reading.json), FirstFault 0.1.0 has 66.0%, HolmesGPT 87.2% and the release candidate 76.6%. The answers of version 0.2.0 were read later in the same way, mixed with some of HolmesGPT's: 138 of 141 verdicts agree, and it has 92.9%.
- **It took three attempts.** The first was stopped after 22 cases because of two mistakes in the setup: old log lines from other cases were still in the cluster, and the tools started before every fault had had time to show. The second was stopped after 19 cases because other work had overloaded the computer, and then the computer crashed and took the runs with it. In both, HolmesGPT was ahead too: 93.9% against 75.8% on the first 22 cases, and 100% against 89.6% on the 16 cases that survived the crash. What is left of them is in [results/holmesgpt](results/holmesgpt).
- **The computer was overloaded at times, and that left traces.** It made programs of the cluster itself restart. They were replaced between the cases, and FirstFault 0.1.0 took that for the cause in 9 runs. 6 of them failed, but 5 of those lacked the log line that mattered anyway. So this cost it at most one run.
- **The times are rough,** for the same reason.

### A small model on a laptop

Logs and settings of a cluster are often confidential, so it would be good if they never had to leave your computer. I tried that with Qwen 3.5, a free model with 9 billion parameters, on a MacBook with an M4. It investigated the same saved clusters, with one run per case and an hour for each. I stopped after 23 of the 47 cases, because the result was clear:

| Model | Solved | Wrong | No answer after an hour |
| --- | --- | --- | --- |
| Qwen 3.5 9B on the laptop | 7 of 23 | 6 | 10 |
| DeepSeek V4.1 Flash, three runs each | 65 of 69 | 4 | 0 |

It finds simple causes, such as a missing environment variable, in 5 to 8 minutes. In harder cases, it asks one question after the other and gets nowhere. For much of the time, other programs used the laptop too, so on an idle one, some of the 10 might have got an answer. But it would still be far behind. [Every run](results/local-model/summary.md)

## The rematch with HolmesGPT

The first match was on HolmesGPT's own test cases, so the rematch is on neutral ground. [SREGym](https://github.com/SREGym/SREGym), a benchmark by university researchers, breaks an application in a running cluster and asks an agent what is wrong. HolmesGPT is one of its official agents.

I locked all 17 faults of SREGym's standard set, let FirstFault practise on 20 others, froze it as 0.3.0rc1 and published the [plan](https://github.com/AdrianTrill/FirstFault/releases/tag/frozen-sregym). Then both tools played the 17 faults. For each one, SREGym broke the cluster once, and six investigations started at that moment, three for each tool. Both had the same model with the same settings, 60 turns and half an hour. SREGym's own judge graded the answers.

| Tool | Found the cause | 95% interval | In all 3 runs | Seconds | Model calls | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| **HolmesGPT 0.50.0** | **90.2%** | 80% to 98% | 13 of 17 | 211 | 28 | $0.045 |
| FirstFault 0.3.0rc1 | 76.5% | 53% to 94% | 13 of 17 | 271 | 17 | $0.041 |

HolmesGPT is 13.7 points ahead (-2 to 33). With 17 faults, that can still be chance, so by the plan it counts as a draw. But FirstFault did not win, although it had practised on this benchmark and HolmesGPT had not. Every run, with its answer and the judge's votes, is in [results/sregym](results/sregym).

### Why FirstFault lost points

It found 13 faults in all three runs, and the other 4 in none:

| Fault | What happened |
| --- | --- |
| Somebody gave a running cache a password | FirstFault saw that nobody could connect, but not why. Only the running program knew. HolmesGPT asked it, with a command inside the container. |
| Repeated requests keep an overload going | FirstFault blamed the limit that was exceeded, and not the repeats that exceed it. The application counts them itself, but FirstFault didn't read such metrics. |
| A webhook gives every new pod far too little memory | FirstFault explained it completely, but blamed the program behind the webhook instead of its configuration. HolmesGPT failed 2 of its 3 runs here. |
| One broken message blocks a Kafka queue | FirstFault found it every time, but it also blamed Kafka for running out of memory. That was true, but [HolmesGPT had caused it](#reading-is-not-the-same-as-touching). |

HolmesGPT failed 5 runs. In one of them, it waited half an hour for a search that never ended, because its [time limit](https://github.com/HolmesGPT/holmesgpt/blob/0.50.0/holmes/plugins/toolsets/bash/common/bash.py#L54) doesn't stop commands with a pipe. I sent its makers [a fix](https://github.com/HolmesGPT/holmesgpt/pull/2934).

### Reading is not the same as touching

FirstFault only reads. HolmesGPT also runs commands inside containers: [267 of them](results/sregym/commands-in-containers.json) in this match, in 32 of its 51 runs. That is how it found the password.

It also has a price. On the Kafka fault, all three of its runs started programs inside the Kafka container at the same time. The memory ran out, Kafka was killed twice, and its queue was empty afterwards. Two of the runs noticed and said so. FirstFault was looking at the same cluster, and took the crash for a second fault. That cost it all three runs.

Letting all runs share a cluster was my idea, not HolmesGPT's. So I played this fault once more afterwards, with the tools apart: first FirstFault, then one HolmesGPT after another. Now [both found the cause in all three runs](results/sregym-apart), and HolmesGPT crashed nothing. This doesn't change the result above, because I did it after seeing the scores. Counted this way, it would be 82% against 92%.

### What version 0.3 does better

- It reads the metrics that applications keep about themselves, and lists what changed most.
- It names the services that don't answer the monitoring's probes.
- It notices calls that are repeated after they failed.
- If reading isn't enough, it names the command that would settle it.
- It asks whether an overload would go on without the repeated calls, and leaves out faults that have nothing to do with the problem.
- It hides passwords in more places, and no longer mistakes the work of extensions for edits. Two code reviews during the match found 39 bugs, which are fixed.

On the same 17 faults, [saved on GitHub's computers](https://huggingface.co/datasets/AdrianTrill/broken-kubernetes-clusters), version 0.3.0 finds the cause in 88.2% of its runs, about as often as HolmesGPT did. **This is no fair comparison,** because it was made after seeing these faults. Three of them still cause trouble: it never explains the cache's password, blames the repeated requests in only one of three runs, and the Kafka message in two of three.

On HolmesGPT's own 47 cases, it passes [92.9%](#what-version-02-does-better), and in a last round it solved 17 of the 20 practice faults.

### How far to trust the rematch

- **I practised on this benchmark, HolmesGPT didn't.** FirstFault was improved on 20 other faults of SREGym until it solved 18 of them. HolmesGPT 0.50.0 played as its makers published it, with the prompt and the tools that SREGym's makers gave it.
- **I knew the names of the 17 faults.** SREGym's documentation lists them, and some say a lot, such as `network_policy_block`. I added nothing because of them and didn't read their definitions before the match, but nobody can prove such a thing.
- **Two faults were played twice.** Three runs of HolmesGPT crashed within 15 seconds, because its copies shared a file that they shouldn't have. That was a mistake of the match. So I [published the reason](https://github.com/AdrianTrill/FirstFault/releases/tag/frozen-sregym-2), gave every copy a folder of its own, and let both tools play both faults again, before any answer was graded.
- **A model is the judge,** the same one that both tools use. As a check, another model read all 102 answers without knowing which tool wrote them. It agrees on 96 of them, and comes to exactly the same two percentages.
- **It is one model and 17 faults.** With another model, both tools could do better or worse.
- **Only the diagnosis counts.** SREGym also asks agents to repair the cluster. HolmesGPT can do that. FirstFault never changes anything.

## Where this differs from ITBench-AA's official setup

- **Answer matcher.** The official one is GPT-5.5. This project uses the same DeepSeek model for matching, to avoid paid APIs. Each answer is matched three times and the majority counts. See [how far to trust it](#how-far-to-trust-the-answer-matcher).
- **Context window.** The server allows 262,144 tokens, less than the model's maximum, so Stirrup summarises long runs earlier.
- **Sandbox.** The rules name no base image or memory limit. This uses `python:3.12-slim` with 2.5 GB.
- **Cases the rules leave open.** A missing or invalid answer scores 0. A repeated name counts once. Alias groups that share a member are merged. An answer file counts even if the agent never calls the finish tool.

## How the tests stay fair

- **Locked incidents.** 12 of the 40 public incidents are for development. The other 28 couldn't be downloaded until the code was frozen, at the tag [`frozen`](https://github.com/AdrianTrill/FirstFault/tree/frozen). The [split](src/firstfault/data/split.json) was drawn with a fixed seed and committed before any data was downloaded. RCAEval's 108 locked cases were drawn the same way.
- **No answers in reach.** Answers are stored apart from the incidents, and only an explicit list of files is copied into the sandbox.
- **No internet.** The standard agent's commands run in a Docker container without a network. FirstFault's SQL runs on a DuckDB connection that can't open files or change its own settings.
- **Every test has its own freeze.** The code refuses to play locked incidents unless it is identical to a tagged version. The plans for the two later tests are in their tags.
- **Official scoring.** Names are matched with the published grading prompt, and the score is computed in Python: 0 if any root cause is missed, otherwise the share of named entities that are real root causes.
- **Setup failures don't count.** A run that breaks because of the setup is logged and repeated, never scored as a wrong answer.

The [tests](tests) try to break each of these rules.

### What happened during the tests

- The model server failed for a few minutes during the final test. The 7 runs it interrupted were repeated.
- One command of the standard agent hit the sandbox's memory limit. That run was repeated with 6 GB, before any score was known.
- During the match against HolmesGPT, programs of the test cluster itself restarted five times because the computer was overloaded. Cases 70, 74 and 240 were repeated for all tools. Case 240 creates 2,000 pods, and overloaded the small cluster by itself three times. The model server failed during cases 76 and 77, and their 18 runs were repeated.
- During the later tests, the computer's disk filled up once, and one reading of the sandbox's memory failed. The runs this interrupted were repeated. No finished run was affected.
- After the scoring of the final test, the check on the answer matcher crashed on a pattern that isn't a valid regular expression. Fixing it changed no score. Counting doubtful matches as wrong was added after the test.

## Repeat the tests

You need [uv](https://docs.astral.sh/uv/), Docker, any OpenAI-compatible API, and 10 GB of free disk space for the development incidents or 35 GB for all.

```sh
uv sync
cp .env.example .env        # then fill in your API's address and key
uv run firstfault download  # the 12 development incidents
uv run firstfault baseline  # 36 runs; continues where it stopped
uv run firstfault run       # the same for FirstFault 2
uv run firstfault score
uv run firstfault report
uv run firstfault check-answers  # compares the benchmark's answers with its data
uv run pytest               # needs Docker running, but no API
```

RCAEval needs 25 GB more:

```sh
uv run firstfault rcaeval download
uv run firstfault rcaeval run --agent firstfault  # or standard, reference, baro, growth
uv run firstfault rcaeval report
```

The comparison with HolmesGPT needs `kubectl` and a [kind](https://kind.sigs.k8s.io/) cluster of its own, because the cases create and delete namespaces:

```sh
bash .github/cluster.sh                 # creates one on Linux, by HolmesGPT's recipe
uv run firstfault holmes download
uv run firstfault holmes play --trial   # three cases that don't count
uv run firstfault holmes score --results data/holmesgpt/trial
uv run firstfault holmes report --results data/holmesgpt/trial
```

The rematch on SREGym needs a Linux computer with Docker, [kind](https://kind.sigs.k8s.io/), `kubectl`, Helm and `jq`. It was played with 8 cores and 32 GB of memory:

```sh
bash integrations/sregym/setup.sh                       # SREGym, its cluster and the tools
uv run firstfault sregym meter --host 172.17.0.1 &      # passes the calls on to your model
METER=http://172.17.0.1:8011 MODEL=your-model \
  bash integrations/sregym/match.sh played missing_env_variable_astronomy_shop
uv run firstfault sregym score played --sregym data/sregym/source --results trial
uv run firstfault sregym report --results trial
```

All of these only play cases that are meant for trying things out. To repeat a test, check out its tag. Then add `--final` to the commands of the two benchmarks, and for ITBench-AA also `--locked` to `download`. For the match against HolmesGPT, leave out `--trial`, and for the rematch, leave out the name of the fault and `--results`.

| Test | Tag |
| --- | --- |
| FirstFault against the standard agent | [`frozen`](https://github.com/AdrianTrill/FirstFault/tree/frozen) |
| What the lead is made of: `baseline --with-rule` and `run --design with-rule` | [`frozen-extra`](https://github.com/AdrianTrill/FirstFault/tree/frozen-extra) |
| RCAEval | [`frozen-rcaeval-firstfault`](https://github.com/AdrianTrill/FirstFault/tree/frozen-rcaeval-firstfault) |
| The simple rule on RCAEval: `rcaeval run --agent growth` | [`frozen-rcaeval-growth`](https://github.com/AdrianTrill/FirstFault/tree/frozen-rcaeval-growth) |
| FirstFault against HolmesGPT | [`frozen-holmesgpt-3`](https://github.com/AdrianTrill/FirstFault/tree/frozen-holmesgpt-3) |
| The rematch on SREGym | [`frozen-sregym`](https://github.com/AdrianTrill/FirstFault/tree/frozen-sregym), and for faults 11 and 12 [`frozen-sregym-2`](https://github.com/AdrianTrill/FirstFault/tree/frozen-sregym-2) |

### Measure a new version

A new version can be measured without a cluster. The [84 broken clusters](https://huggingface.co/datasets/AdrianTrill/broken-kubernetes-clusters) that version 0.3.0 was measured on are saved on Hugging Face, and your model investigates the copies:

```sh
uv run hf download AdrianTrill/broken-kubernetes-clusters recordings.tar.gz --repo-type dataset --local-dir data
tar -xzf data/recordings.tar.gz -C data
```

Raise the version in `pyproject.toml` first, because the results are stored under it. For the 47 faults of HolmesGPT's cases:

```sh
uv run firstfault holmes download --cases-only
uv run firstfault holmes investigate    # three runs per case; continues where it stopped
uv run firstfault holmes score
uv run firstfault holmes report
```

To measure another model, name it in `.env` and keep its runs apart. A model on your own computer can only do one run at a time:

```sh
uv run firstfault holmes investigate --results results/my-model --repeats 1 --parallel 1
uv run firstfault holmes score --results results/my-model    # with the judge's model in .env again
uv run firstfault holmes report --results results/my-model
```

SREGym's faults work in the same way: the 17 of the rematch, or the 20 in `data/sregym/practice`. SREGym's judge needs a copy of SREGym with its Python environment, which `integrations/sregym/setup.sh` prepares.

```sh
uv run firstfault sregym investigate data/sregym/rematch --sregym data/sregym/source
```

If the new version reads more from a cluster than the old one, record them again. Start the workflows [Broken clusters](.github/workflows/clusters.yml) and [Practice faults](.github/workflows/practice.yml) in your fork. They take about 20 and 40 minutes and need no key. The second one plays the 20 practice faults unless you name others.

```sh
gh run download RUN_ID --name clusters --dir data/holmesgpt/clusters
gh run download RUN_ID --name faults --dir data/sregym/practice
```

## Where to find what

| Folder | What is in it |
| --- | --- |
| [src/firstfault/agent](src/firstfault/agent) | FirstFault: the timeline, the graph, the tools, the checklist and the prompts |
| [src/firstfault/baseline](src/firstfault/baseline) | The standard agent, rebuilt from the benchmark's rules |
| [src/firstfault/live](src/firstfault/live) | Reading a running cluster, and the page of an investigation |
| [src/firstfault/demo](src/firstfault/demo) | The made-up outage and the recorded run |
| [src/firstfault/sandbox](src/firstfault/sandbox) | The container without a network, and the locked database |
| [src/firstfault/scoring](src/firstfault/scoring) | The answer matcher and the official score |
| [src/firstfault/rcaeval](src/firstfault/rcaeval) | The second benchmark |
| [src/firstfault/holmes](src/firstfault/holmes) | The match against HolmesGPT |
| [src/firstfault/sregym](src/firstfault/sregym) | The faults of the rematch, and its results |
| [integrations/sregym](integrations/sregym) | FirstFault as an agent of SREGym |
| [src/firstfault/report](src/firstfault/report) | Intervals, tables and the website's data |
| [results](results) | Every run of every test, with its answer and score |
| [web](web) | The website, and the page of an investigation. Start with `npm ci` and `npm run dev`; `npm run build:page` puts the page into the Python package |

## Data

The incidents, the agent prompt and the grading prompt come from [ITBench-AA](https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA) by Artificial Analysis, based on IBM's [ITBench](https://github.com/itbench-hub/ITBench).

The second benchmark is [RCAEval](https://zenodo.org/records/14590730) by Luan Pham and others. Its own agent and BARO run with [its code](https://github.com/phamquiluan/RCAEval).

The cases of the first match, and the prompt of its judge, come from [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) 0.50.0, licensed under [Apache 2.0](https://github.com/HolmesGPT/holmesgpt/blob/0.50.0/LICENSE).

The faults of the rematch and its judge come from [SREGym](https://github.com/SREGym/SREGym) by [Jackson Clark, Yiming Su and others](https://arxiv.org/abs/2605.07161), licensed under MIT.

The recordings of 84 clusters that were broken with these cases and faults are [on Hugging Face](https://huggingface.co/datasets/AdrianTrill/broken-kubernetes-clusters), for anyone who wants to test an agent on them.

ITBench-AA and RCAEval are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [results](results) and the [website](https://adriantrill.github.io/FirstFault/) quote short excerpts from them.

## License

[MIT](LICENSE)
