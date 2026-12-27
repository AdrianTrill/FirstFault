# FirstFault

An AI agent that finds the root cause of Kubernetes incidents, measured on the public [ITBench-AA](https://artificialanalysis.ai/evaluations/itbench-aa) benchmark.

**Status:** in development. Both agents are measured on the 12 development incidents. The final test on the 28 locked incidents comes next.

## How it works

1. **Facts come from code.** Each incident is loaded into DuckDB. Plain code lists every change to the cluster field by field, works out calls, errors and latency per minute, and builds a graph of what depends on what.
2. **List suspects.** The model gets a timeline of these facts, SQL access and the graph, and lists up to five suspects.
3. **Test each one.** Every suspect gets a fresh conversation that tries to prove the claim wrong.
4. **Drop the symptoms.** Suspects that another one explains are dropped. Every root cause must cite rows that exist and that name it, and code checks both.

All steps together get the same model and the same 100 turns as the standard agent.

## Results on the development incidents

DeepSeek V4.1 Flash (1017) at maximum reasoning effort, three runs on each of the 12 incidents:

| | Standard agent | FirstFault |
| --- | --- | --- |
| Score | 30.1% | **73.6%** |
| 95% interval | 8% to 55% | 51% to 93% |
| Turns per run | 68 | 60 |
| Minutes per run | 7.8 | 5.8 |
| Cost per run | $0.09 | $0.08 |

The difference is 43.5 points (95% interval, paired by incident: 18.5 to 69.4). FirstFault was tuned on these incidents, so expect less on the locked ones.

The model is self-hosted, so the runs were free. The cost is what the same tokens would cost at the median public price. Every run and its score is in [results/development](results/development). Don't compare the scores with the public leaderboard, which also covers 19 private incidents.

### What each part adds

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
- **The four steps add nothing measurable.** One plain conversation with the same tools and rule scores the same. Without the rule, the steps even lower the score. They stay for the final test because they were the planned design, and a tie is no reason to change it.
- **The rule about edits came from the answers.** It says that when a setting is edited and services are restarted within the same minute, the edited object is the root cause. It was written after seeing what the development answers expect, so results are also shown apart:

| Incidents | Number | Standard agent | FirstFault |
| --- | --- | --- | --- |
| The rule applies | 5 | 8.9% | 76.7% |
| All others | 7 | 45.2% | 71.4% |

### Doubts about some expected answers

- **Scenario-13** expects a feature flag that was edited to make every payment fail. But once the payment service is back up, it shows no errors. The flag server copies its settings from the config map only when it starts, and no restart of it was recorded. The outage fits the restart of the payment service better. The rule about edits follows the benchmark anyway.
- **Scenario-1 and Scenario-9** have an edit to the same flag, but expect different answers: the load generator in one, the config map in the other.
- **Scenario-102** expects the namespace, while the official prompt's own example says to name the resource quota. Both agents name the quota and score 0.

### Where this differs from the official setup

- **Answer matcher.** The official one is GPT-5.5. This project uses the same DeepSeek model for matching, to avoid paid APIs. Each answer is matched three times and the majority counts. As a check, every match is compared with the ground truth's own name patterns. So far, all 291 agree.
- **Context window.** The server allows 262,144 tokens, less than the model's maximum, so Stirrup summarises long runs earlier.
- **Sandbox.** The rules name no base image or memory limit. This uses `python:3.12-slim` with 2.5 GB.
- **Cases the rules leave open.** A missing or invalid answer scores 0. A repeated name counts once. Alias groups that share a member are merged. An answer file counts even if the agent never calls the finish tool.

## How the test stays fair

- **Locked incidents.** 12 of the 40 public incidents are for development. The other 28 can't be downloaded until the code is frozen. The [split](src/firstfault/data/split.json) was drawn with a fixed seed and committed before any data was downloaded.
- **No answers in reach.** Answers are stored apart from the incidents, and only an explicit list of files is copied into the sandbox.
- **No internet.** The standard agent's commands run in a Docker container without a network. FirstFault's SQL runs on a DuckDB connection that can't open files or change its own settings.
- **Official scoring.** Names are matched with the published grading prompt, and the score is computed in Python: 0 if any root cause is missed, otherwise the share of named entities that are real root causes.
- **Setup failures don't count.** A run that breaks because of the setup is logged and repeated, never scored as a wrong answer.
- **Analysis fixed in advance.** The report's code, including the split by the rule about edits, was written before the locked incidents were downloaded.

The [tests](tests) try to break each of these rules.

## Setup

You need [uv](https://docs.astral.sh/uv/), Docker, about 10 GB of free disk space and any OpenAI-compatible API.

```sh
uv sync
cp .env.example .env        # then fill in your API's address and key
uv run firstfault download  # the 12 development incidents, about 9 GB
uv run firstfault baseline  # 36 runs; continues where it stopped
uv run firstfault run       # the same for FirstFault
uv run firstfault score
uv run firstfault report
uv run pytest               # needs Docker running, but no API
```

## Data

The incidents, the agent prompt and the grading prompt come from [ITBench-AA](https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA) by Artificial Analysis, based on IBM's [ITBench](https://github.com/itbench-hub/ITBench). The dataset is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [results](results) quote short excerpts from it.

## License

[MIT](LICENSE)
