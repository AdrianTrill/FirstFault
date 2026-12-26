# FirstFault

An AI agent that finds the root cause of Kubernetes incidents, measured on the public [ITBench-AA](https://artificialanalysis.ai/evaluations/itbench-aa) benchmark.

**Status:** in development. The data, the sandbox and the scorer are ready. The agents come next.

## How the test stays fair

- **Locked incidents.** 12 of the 40 public incidents are for development. The other 28 can't be downloaded until the code is frozen. The [split](src/firstfault/data/split.json) was drawn with a fixed seed and committed before any data was downloaded.
- **No answers in reach.** Answers are stored apart from the incidents, and only an explicit list of files is copied into the sandbox.
- **No internet.** The baseline's commands run in a Docker container without a network. FirstFault's SQL runs on a DuckDB connection that can't open files or change its own settings.
- **Official scoring.** Names are matched with the published grading prompt, and the score is computed in Python: 0 if any root cause is missed, otherwise the share of named entities that are real root causes.

The [tests](tests) try to break each of these rules.

## Setup

You need [uv](https://docs.astral.sh/uv/), Docker and about 10 GB of free disk space.

```sh
uv sync
uv run firstfault download  # the 12 development incidents, about 9 GB
uv run pytest               # needs Docker running
```

## Data

The incidents, the agent prompt and the grading prompt come from [ITBench-AA](https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA) by Artificial Analysis, based on IBM's [ITBench](https://github.com/itbench-hub/ITBench). The dataset is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## License

[MIT](LICENSE)
