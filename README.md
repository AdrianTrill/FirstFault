# FirstFault

An AI agent that finds the root cause of Kubernetes incidents, measured on the public [ITBench-AA](https://artificialanalysis.ai/evaluations/itbench-aa) benchmark.

**Status:** in development. The benchmark's standard agent is measured on the 12 development incidents. FirstFault comes next.

## The standard agent so far

DeepSeek V4.1 Flash (1017) at maximum reasoning effort, three runs on each of the 12 development incidents:

| Score | Finished | Turns per run | Minutes per run | Cost per run |
| --- | --- | --- | --- | --- |
| 30.1% | 100% | 68 | 7.8 | $0.09 |

The model is self-hosted, so the runs were free. The cost is what the same tokens would cost at the median public price. Every run and its score is in [results/development](results/development).

Don't compare this with the public leaderboard, which also covers 19 private incidents.

### Where this differs from the official setup

- **Answer matcher.** The official one is GPT-5.5. This project uses the same DeepSeek model for matching, to avoid paid APIs. As a check, every match is compared with the ground truth's own name patterns, and `firstfault report` prints how many agree. So far, all of them do.
- **Context window.** The server allows 262,144 tokens, less than the model's maximum, so Stirrup summarises long runs earlier.
- **Sandbox.** The rules name no base image or memory limit. This uses `python:3.12-slim` with 2.5 GB.
- **Cases the rules leave open.** A missing or invalid answer scores 0. A repeated name counts once. Alias groups that share a member are merged. An answer file counts even if the agent never calls the finish tool.

## How the test stays fair

- **Locked incidents.** 12 of the 40 public incidents are for development. The other 28 can't be downloaded until the code is frozen. The [split](src/firstfault/data/split.json) was drawn with a fixed seed and committed before any data was downloaded.
- **No answers in reach.** Answers are stored apart from the incidents, and only an explicit list of files is copied into the sandbox.
- **No internet.** The standard agent's commands run in a Docker container without a network. FirstFault's SQL will run on a DuckDB connection that can't open files or change its own settings.
- **Official scoring.** Names are matched with the published grading prompt, and the score is computed in Python: 0 if any root cause is missed, otherwise the share of named entities that are real root causes.
- **Setup failures don't count.** A run that breaks because of the setup is logged and repeated, never scored as a wrong answer.

The [tests](tests) try to break each of these rules.

## Setup

You need [uv](https://docs.astral.sh/uv/), Docker, about 10 GB of free disk space and any OpenAI-compatible API.

```sh
uv sync
cp .env.example .env        # then fill in your API's address and key
uv run firstfault download  # the 12 development incidents, about 9 GB
uv run firstfault baseline  # 36 runs; continues where it stopped
uv run firstfault score
uv run firstfault report
uv run pytest               # needs Docker running, but no API
```

## Data

The incidents, the agent prompt and the grading prompt come from [ITBench-AA](https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA) by Artificial Analysis, based on IBM's [ITBench](https://github.com/itbench-hub/ITBench). The dataset is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [results](results) quote short excerpts from it.

## License

[MIT](LICENSE)
