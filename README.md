# FirstFault

**When a cluster breaks, everything looks guilty. FirstFault finds what broke first.**

It is an AI agent that finds the root cause of Kubernetes incidents. Plain code gathers the facts, the model only interprets them, and every answer cites the rows that support it. It was measured on two public benchmarks, and it works on your own cluster.

[Play an investigation](https://adriantrill.github.io/FirstFault/#play) · [Watch the film](https://adriantrill.github.io/FirstFault/#film) (80 seconds) · [See the page it makes](https://adriantrill.github.io/FirstFault/example.html) · [Read the results](#results-on-itbench-aa)

[![CI](https://github.com/AdrianTrill/FirstFault/actions/workflows/ci.yml/badge.svg)](https://github.com/AdrianTrill/FirstFault/actions/workflows/ci.yml)

[![FirstFault works through one incident: it collects facts, lists suspects, says what became of each, and names a CPU stress test as the root cause.](docs/replay.gif)](https://adriantrill.github.io/FirstFault/#play)

## Try it in a minute

With [uv](https://docs.astral.sh/uv/) installed, this needs no cluster and no API key:

```sh
uvx --from git+https://github.com/AdrianTrill/FirstFault firstfault demo
```

It makes up the outage of a small shop, investigates it, and opens [this page](https://adriantrill.github.io/FirstFault/example.html) in your browser. Only the model's answers are a recording, taken from a real run. The 37,736 rows of data are made up on the spot, and every query and every check really runs.

[<img src="web/src/assets/page.png" width="840" alt="The page of an investigation. It names payment as the root cause, shows that its BANK_URL was changed from port 8080 to 8081, and draws how the failure reached checkout and web. Three other suspects are marked as symptom or unrelated.">](https://adriantrill.github.io/FirstFault/example.html)

## What came out

ITBench-AA is a public benchmark of Kubernetes incidents that comes with its own standard agent. Both agents used the same model, on 28 incidents that stayed locked until the code was frozen. This is where FirstFault's lead comes from:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/lead-dark.svg">
  <img src="docs/lead-light.svg" width="840" alt="The standard agent scores 32.8%. One rule about edits adds 36.8 points, FirstFault's tools, timeline and other instructions add 9.9, and its four separate steps cost 6.9. That leaves 72.6%.">
</picture>

- **FirstFault scores 72.6%, the standard agent 32.8%.** But most of that lead is a single rule in the instructions, which teaches the model to name what was done, not what suffered. With the same rule, the standard agent scores 69.6%.
- **Better tools help.** SQL, a dependency graph and a timeline add about 10 points and need less time.
- **More steps hurt.** Testing every suspect in a conversation of its own sounded better, but it cost 7 points. So version 2 works in one conversation.
- **A second benchmark ends in a tie.** On [RCAEval](#results-on-rcaeval), every agent with a language model finds every fault. It is too easy to tell them apart.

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
  model --> check{"Do the cited<br>rows exist?"}
  check -- "no: try again" --> model
  check -- yes --> answer["Root cause,<br>evidence, replay"]
```

1. **Code collects the facts.** Each incident is loaded into DuckDB. Plain code lists every change to the cluster field by field, works out calls, errors and latency per minute, and builds a graph of what depends on what.
2. **The model investigates.** It starts from a timeline of these facts, and finds out more with SQL and the graph.
3. **It lists its suspects.** Up to five, including the strongest alternative explanation. It tries to prove each one wrong.
4. **It names the root cause.** It must also say why it dropped every other suspect, and cite rows that exist and that name the entity. Code checks this and sends the answer back if anything is missing.

All of this is one conversation of at most 100 turns, the same as for the standard agent. In practice, the model does most of its checking before it writes the list. So the checklist doesn't make it more accurate. It makes it say what it ruled out and why.

### Why it's built this way

- **Facts before opinions.** An incident can hold more than a gigabyte of data, which no model can read. Whatever can be computed is computed: which setting changed, when errors jumped, who calls whom. The model starts from a few dozen dated facts instead of raw files.
- **SQL instead of a shell.** The standard agent searches the files with Python. FirstFault asks a database. In one conversation, that takes 5.3 minutes per run instead of 8.9. The database is read-only, can't open files and can't change its own settings, so the model can't reach anything else, such as the benchmark's answers.
- **Evidence that can be checked.** A cited row doesn't prove an answer right. But a person can check it quickly, and an answer without rows is never accepted.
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
uv tool install git+https://github.com/AdrianTrill/FirstFault
firstfault investigate "The shop's home page shows an error" --open
```

It reads the cluster of your current `kubectl` context and changes nothing. The answer appears in the terminal, and `--open` also shows it as a page: what was changed, which suspects were ruled out and why, and how the failure spread. The page is one file that works offline and sends nothing anywhere. Everything is kept in `~/.firstfault`, which only you can read.

In this recording, someone has given the cart service of Google's [demo shop](https://github.com/GoogleCloudPlatform/microservices-demo) a wrong Redis port. FirstFault finds it in about two minutes:

<img src="docs/live.gif" width="640" alt="A terminal: the shop answers with error 500, and FirstFault names the cart service as the root cause, because its Redis port was changed from 6379 to 6380. It also says why four other suspects are not the cause.">

- **It knows what was edited.** Kubernetes only shows how things are now. FirstFault rebuilds earlier versions from old replica sets, events and edit records. For some edits, such as those of config maps, only the time is known. To know the old values too, leave `firstfault record` running.
- **It can use more data.** Pass `--prometheus` for metrics and alerts, and `--jaeger` for traces.
- **It takes minutes.** `--thorough` gives it the benchmark's 100 turns and more thinking.
- **What the model gets to see.** Objects, events and logs of the last hour. Secrets are never read, and values with confidential names, such as `DB_PASSWORD`, are hidden. Logs are sent as they are, so use a model that you trust with them.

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

- **The rule** says that when a setting is edited and services are restarted within the same minute, the edited object is the root cause, not the services. It was written after seeing what the development answers expect. FirstFault is only 3.0 points ahead of a standard agent that has the rule (-6 to 12), which could be chance.
- **The tools** are SQL, a dependency graph and a timeline. Some of their points may come from other instructions, such as to name "the experiment or schedule instead of one of its runs". This comparison was not in the plan.
- **The four steps** tested each suspect in a conversation of its own. In 8 runs, FirstFault dismissed the right suspect that way, and in 2 more a format check refused the whole list. One conversation did at least as well on every incident.

The model is DeepSeek V4.1 Flash (1017) at maximum reasoning effort. It runs on a private server, so the runs were free. The cost is what the same tokens would cost at the median public price. Every run and its score is in [results/final](results/final). Don't compare the scores with the public leaderboard, which also covers 19 private incidents.

### Why one rule matters so much

The standard agent often understands an incident but names the wrong thing. In ten incidents, the cause is a chaos experiment that shows up in the data. The standard agent was wrong in 15 of these 30 runs, but in 14 of them its own explanation blames the experiment. It just names the damaged service as the root cause. With the rule, it was wrong in 7 runs, and FirstFault's tools in one conversation in none.

So the rule helps even where nothing was edited, because it teaches the model to name what was done, not what suffered. It also means that a good part of this benchmark tests naming, not investigating.

Before the test, the plan was to show the rule's effect by splitting the incidents. That split was too kind to FirstFault, because the rule helps on both sides:

| Agent | The rule applies (8 incidents) | All others (20) |
| --- | --- | --- |
| Standard agent | 14.2% | 40.3% |
| Standard agent, given the rule | 100.0% | 57.5% |
| FirstFault | 91.7% | 65.0% |
| FirstFault's tools and rule, in one conversation | 100.0% | 71.4% |

### FirstFault 2

Version 2 has no separate steps. It works through a checklist in one conversation, says why it ruled out each suspect, and always ends with at least its best lead. On the same incidents it scores 77.1%, and it loses the right suspect in 4 runs instead of 10. But it was built after seeing these incidents, so that isn't a fair test. The [second benchmark](#results-on-rcaeval) is.

### How far to trust the answer matcher

A model decides whether a named entity is one of the expected ones. As a check, every match is compared with the name patterns in the answer files. 409 of 434 agree. The model accepted the other 25: 11 for FirstFault, 9 for the version with one conversation and 5 for the standard agent with the rule. Most are clearly right, such as an experiment with exactly the expected name, but a few are debatable. The last column of the table about the lead counts all 25 as wrong.

### Where it fails

- **Nothing to find (9 runs of every agent).** In Scenario-3, Scenario-26 and Scenario-27, the expected cause isn't in the recorded data. The experiment appears nowhere, or the recording ends before the flag is switched on.
- **The data contradicts the expected answer (5 runs of FirstFault, 2 of the version with one conversation).** These are Scenario-12 and Scenario-31, see [below](#doubts-about-some-of-itbench-aas-answers).
- **Dismissed by its own test (4 runs of FirstFault).** Three are Scenario-80, a network fault between two services.
- **The victim instead of the cause (1 run each).** In Scenario-38, both named the Kafka deployment that had far too many replicas, not the autoscaler that had added them.
- **Rejected by the matcher (1 run of FirstFault).** In Scenario-29, it refused a name that it accepted in another run.

The version with one conversation also loses points by naming too much. In Scenario-33, Scenario-38, Scenario-40 and Scenario-80, it adds a second, unrelated problem to the right cause.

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

## Doubts about some of ITBench-AA's answers

- **Scenario-13** expects a feature flag that was edited to make every payment fail. But once the payment service is back up, it shows no errors. The flag server copies its settings from the config map only when it starts, and no restart of it was recorded. The outage fits the restart of the payment service better. The rule about edits follows the benchmark anyway.
- **Scenario-31** expects a network policy called `frontend-block-all-ports`. But its only rule is empty, which in Kubernetes [allows all traffic](https://kubernetes.io/docs/concepts/services-networking/network-policies/#allow-all-ingress-traffic). Before and after it was created, the front end served about 2,900 calls a minute without errors.
- **Scenario-12** expects two feature flags. The only alert about the application ended two and a half minutes before they were switched on. Afterwards, the two services they should break failed 1 of 16,405 calls.
- **Scenario-1 and Scenario-9** have an edit to the same flag, but expect different answers: the load generator in one, the config map in the other.
- **Scenario-102** expects the namespace, while the official prompt's own example says to name the resource quota. Both agents name the quota and score 0.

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
uv run pytest               # needs Docker running, but no API
```

RCAEval needs 25 GB more:

```sh
uv run firstfault rcaeval download
uv run firstfault rcaeval run --agent firstfault  # or standard, reference, baro, growth
uv run firstfault rcaeval report
```

These commands play the development incidents. To repeat a test, check out its tag and add `--final` to the commands. For ITBench-AA, also add `--locked` to `download`.

| Test | Tag |
| --- | --- |
| FirstFault against the standard agent | [`frozen`](https://github.com/AdrianTrill/FirstFault/tree/frozen) |
| What the lead is made of: `baseline --with-rule` and `run --design with-rule` | [`frozen-extra`](https://github.com/AdrianTrill/FirstFault/tree/frozen-extra) |
| RCAEval | [`frozen-rcaeval-firstfault`](https://github.com/AdrianTrill/FirstFault/tree/frozen-rcaeval-firstfault) |
| The simple rule on RCAEval: `rcaeval run --agent growth` | [`frozen-rcaeval-growth`](https://github.com/AdrianTrill/FirstFault/tree/frozen-rcaeval-growth) |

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
| [src/firstfault/report](src/firstfault/report) | Intervals, tables and the website's data |
| [results](results) | Every run of every test, with its answer and score |
| [web](web) | The website, and the page of an investigation. Start with `npm ci` and `npm run dev`; `npm run build:page` puts the page into the Python package |

## Data

The incidents, the agent prompt and the grading prompt come from [ITBench-AA](https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA) by Artificial Analysis, based on IBM's [ITBench](https://github.com/itbench-hub/ITBench).

The second benchmark is [RCAEval](https://zenodo.org/records/14590730) by Luan Pham and others. Its own agent and BARO run with [its code](https://github.com/phamquiluan/RCAEval).

Both datasets are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [results](results) and the [website](https://adriantrill.github.io/FirstFault/) quote short excerpts from them.

## License

[MIT](LICENSE)
