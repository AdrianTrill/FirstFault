# FirstFault

An AI agent that finds the root cause of Kubernetes incidents, measured on the public [ITBench-AA](https://artificialanalysis.ai/evaluations/itbench-aa) benchmark. [Watch one investigation, step by step](https://adriantrill.github.io/FirstFault/).

[![FirstFault works through one incident: it collects facts, lists suspects, tests each one, and names a scheduled CPU stress experiment as the root cause.](docs/replay.gif)](https://adriantrill.github.io/FirstFault/)

## Result

Both agents played 28 incidents that stayed locked until the code was frozen, three times each, with the same model:

| | Standard agent | FirstFault |
| --- | --- | --- |
| Score | 32.8% | **72.6%** |
| 95% interval | 20% to 47% | 58% to 86% |
| Turns per run | 71 | 64 |
| Minutes per run | 8.9 | 7.4 |
| Cost per run | $0.09 | $0.09 |

FirstFault scores **39.8 points higher** (95% interval, paired by incident: 23 to 56). It does better on 17 incidents, the same on 8 and worse on 3.

The model is DeepSeek V4.1 Flash (1017) at maximum reasoning effort. It runs on a private server, so the runs were free. The cost is what the same tokens would cost at the median public price. Every run and its score is in [results/final](results/final). Don't compare the scores with the public leaderboard, which also covers 19 private incidents.

### How much comes from one rule

FirstFault is told that when a setting is edited and services are restarted within the same minute, the edited object is the root cause. That rule was written after seeing what the development answers expect. So its effect is shown apart, as decided before the test:

| Incidents | Number | Standard agent | FirstFault | Lead (95% interval) |
| --- | --- | --- | --- | --- |
| The rule applies | 8 | 14.2% | 91.7% | 77.4 (56 to 93) |
| All others | 20 | 40.3% | 65.0% | 24.7 (7 to 44) |

### How far to trust the answer matcher

A model decides whether a named entity is one of the expected ones. As a check, every match is compared with the name patterns in the answer files. 209 of 220 agree. The other 11 are all FirstFault's, and all were decided in its favour. Most are clearly right, such as an experiment with exactly the expected name. A few are debatable.

Even if all 11 are counted as wrong, FirstFault leads by 27.9 points (13 to 43). But where the rule doesn't apply, only 8.1 points remain (-3 to 20), which could be chance.

### Where it fails

FirstFault found the expected cause in 64 of 84 runs, the standard agent in 39. The other 20 went wrong like this:

- **Nothing to find (9 runs).** In Scenario-3, Scenario-26 and Scenario-27, the expected cause isn't in the recorded data. The experiment appears nowhere, or the recording ends before the flag is switched on.
- **Suspected, then dismissed by its own test (8 runs).** Three of these are Scenario-80, a network fault between two services. In three others, the data supports the dismissal (Scenario-12 and Scenario-31, see [below](#doubts-about-some-expected-answers)).
- **List of suspects refused (2 runs).** In Scenario-31, the list held the right network policy, but a format check refused it because of a different suspect. That was the last turn of the step, so the run ended with 60 of its 100 turns unused.
- **Rejected by the matcher (1 run).** In Scenario-29, the matcher refused a name that it accepted in another run.

## Use it on your own cluster

```sh
uv run firstfault investigate "The shop's home page shows an error"
```

It reads the cluster of your current `kubectl` context and changes nothing. This is a real answer, shortened. Someone had given the cart service of Google's [demo shop](https://github.com/GoogleCloudPlatform/microservices-demo) a wrong Redis port. It took 62 seconds:

```
ROOT CAUSE

  shop/Deployment/cartservice
    The cartservice Deployment's REDIS_ADDR env was edited at 12:29:03 from redis-cart:6379 to
    redis-cart:6380, but the redis-cart Service only listens on 6379 (objects:99, objects:31). [...]
    downstream, the frontend's home page and cart requests return 500 'could not retrieve cart'.

  Evidence
    [changes:2] 12:29:03 shop/Deployment/cartservice updated
    spec.template.spec.containers[server].env[REDIS_ADDR].value: redis-cart:6379 -> redis-cart:6380
    [...]

NOT THE CAUSE

  shop/Deployment/redis-cart (unrelated)
    The redis-cart pod is Running and Ready:true with containerPort 6379 [...]
```

- **It knows what was edited.** Kubernetes only shows how things are now. FirstFault rebuilds earlier versions from old replica sets, events and edit records. For some edits, such as those of config maps, only the time is known. To know the old values too, leave `firstfault record` running.
- **It can use more data.** Pass `--prometheus` for metrics and alerts, and `--jaeger` for traces.
- **It takes minutes.** `--thorough` gives it the benchmark's 100 turns and more thinking.
- **What the model gets to see.** Objects, events and logs of the last hour. Secrets are never read, and values with confidential names, such as `DB_PASSWORD`, are hidden. Logs are sent as they are.

## How it works

1. **Facts come from code.** Each incident is loaded into DuckDB. Plain code lists every change to the cluster field by field, works out calls, errors and latency per minute, and builds a graph of what depends on what.
2. **List suspects.** The model gets a timeline of these facts, SQL access and the graph, and lists up to five suspects.
3. **Test each one.** Every suspect gets a fresh conversation that tries to prove the claim wrong.
4. **Drop the symptoms.** Suspects that another one explains are dropped. Every root cause must cite rows that exist and that name it, and code checks both.

All steps together get the same model and the same 100 turns as the standard agent.

## What each part adds

Measured on the 12 development incidents, three runs each. FirstFault was tuned on them.

| Version | Score |
| --- | --- |
| Standard agent | 30.1% |
| FirstFault's tools, in one conversation | 56.5% |
| + timeline | 52.5% |
| + rule about edits | 73.6% |
| + suspects listed, all named | 60.7% |
| + each suspect tested | 73.6% |
| + symptoms dropped = FirstFault | 73.6% |
| FirstFault without the rule about edits | 44.4% |

- **The tools help most.** Replacing the shell with SQL and the dependency graph adds 26 points (7 to 49).
- **The four steps add nothing measurable.** One plain conversation with the same tools and rule scores the same. Without the rule, the steps even lower the score. They stayed because they were the planned design, and a tie was no reason to change it.

## Doubts about some expected answers

- **Scenario-13** expects a feature flag that was edited to make every payment fail. But once the payment service is back up, it shows no errors. The flag server copies its settings from the config map only when it starts, and no restart of it was recorded. The outage fits the restart of the payment service better. The rule about edits follows the benchmark anyway.
- **Scenario-31** expects a network policy called `frontend-block-all-ports`. But its only rule is empty, which in Kubernetes [allows all traffic](https://kubernetes.io/docs/concepts/services-networking/network-policies/#allow-all-ingress-traffic). Before and after it was created, the front end served about 2,900 calls a minute without errors.
- **Scenario-12** expects two feature flags. The only alert about the application ended two and a half minutes before they were switched on. Afterwards, the two services they should break failed 1 of 16,405 calls.
- **Scenario-1 and Scenario-9** have an edit to the same flag, but expect different answers: the load generator in one, the config map in the other.
- **Scenario-102** expects the namespace, while the official prompt's own example says to name the resource quota. Both agents name the quota and score 0.

## Where this differs from the official setup

- **Answer matcher.** The official one is GPT-5.5. This project uses the same DeepSeek model for matching, to avoid paid APIs. Each answer is matched three times and the majority counts. The section on the answer matcher above shows how far to trust it.
- **Context window.** The server allows 262,144 tokens, less than the model's maximum, so Stirrup summarises long runs earlier.
- **Sandbox.** The rules name no base image or memory limit. This uses `python:3.12-slim` with 2.5 GB.
- **Cases the rules leave open.** A missing or invalid answer scores 0. A repeated name counts once. Alias groups that share a member are merged. An answer file counts even if the agent never calls the finish tool.

## How the test stays fair

- **Locked incidents.** 12 of the 40 public incidents are for development. The other 28 couldn't be downloaded until the code was frozen, at the tag [`frozen`](https://github.com/AdrianTrill/FirstFault/tree/frozen). The [split](src/firstfault/data/split.json) was drawn with a fixed seed and committed before any data was downloaded.
- **No answers in reach.** Answers are stored apart from the incidents, and only an explicit list of files is copied into the sandbox.
- **No internet.** The standard agent's commands run in a Docker container without a network. FirstFault's SQL runs on a DuckDB connection that can't open files or change its own settings.
- **Official scoring.** Names are matched with the published grading prompt, and the score is computed in Python: 0 if any root cause is missed, otherwise the share of named entities that are real root causes.
- **Setup failures don't count.** A run that breaks because of the setup is logged and repeated, never scored as a wrong answer.

The [tests](tests) try to break each of these rules.

### What happened during the final test

- The model server failed for a few minutes. The 7 runs it interrupted were repeated.
- One command of the standard agent hit the sandbox's memory limit. That run was repeated with 6 GB, before any score was known.
- After scoring, the check on the answer matcher crashed on a pattern that isn't a valid regular expression. Fixing it changed no score. The worst case above was added after the test.

## Setup

You need [uv](https://docs.astral.sh/uv/), Docker, any OpenAI-compatible API, and 10 GB of free disk space for the development incidents or 35 GB for all.

```sh
uv sync
cp .env.example .env        # then fill in your API's address and key
uv run firstfault download  # the 12 development incidents
uv run firstfault baseline  # 36 runs; continues where it stopped
uv run firstfault run       # the same for FirstFault
uv run firstfault score
uv run firstfault report
uv run pytest               # needs Docker running, but no API
```

The website is in [web](web). Run it with `npm ci` and `npm run dev`.

To repeat the final test, run `git checkout frozen`. Then add `--locked` to `download` and `--final` to the other commands.

## Data

The incidents, the agent prompt and the grading prompt come from [ITBench-AA](https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA) by Artificial Analysis, based on IBM's [ITBench](https://github.com/itbench-hub/ITBench). The dataset is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [results](results) and the [website](https://adriantrill.github.io/FirstFault/) quote short excerpts from it.

## License

[MIT](LICENSE)
