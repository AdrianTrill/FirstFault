# FirstFault

**When a cluster breaks, everything looks guilty. FirstFault finds what broke first.**

It is an AI agent that finds the root cause of Kubernetes incidents. Plain code gathers the facts, the model only interprets them, and every answer cites the rows that support it. It only ever reads your cluster.

[Website](https://adriantrill.github.io/FirstFault/) · [Source and full results](https://github.com/AdrianTrill/FirstFault) · [Film](https://adriantrill.github.io/FirstFault/#film) (98 seconds, with sound)

## Try it in a minute

With [uv](https://docs.astral.sh/uv/) installed, this needs no cluster and no API key:

```sh
uvx --python 3.12 firstfault demo
```

FirstFault runs on Python 3.12. If you don't have it, uv downloads it. The demo makes up the outage of a small shop, investigates it, and opens [this page](https://adriantrill.github.io/FirstFault/example.html) in your browser. Only the model's answers are a recording, taken from a real run.

[![The page of an investigation. It names the payment service as the root cause, shows which setting was changed, and draws how the failure spread.](https://raw.githubusercontent.com/AdrianTrill/FirstFault/main/web/src/assets/page.png)](https://adriantrill.github.io/FirstFault/example.html)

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

It reads the cluster of your current `kubectl` context and changes nothing. Most answers take one to five minutes. They name what fails, what made it fail, the evidence, a possible fix, and the suspects that it ruled out.

The model gets to see objects, events and logs of the last hour. Passwords, tokens and keys are hidden wherever a name gives them away. Logs are sent as they are, so use a model that you trust with them. [Everything it can do, and what it can't](https://github.com/AdrianTrill/FirstFault#use-it-on-your-own-cluster)

## How good is it?

In the last fair comparison, on 17 faults that it had never seen, it found the cause in 76.5% of its runs. [HolmesGPT](https://github.com/HolmesGPT/holmesgpt), a much bigger project, found it in 90.2% with the same model. It can also run commands in your containers, which FirstFault never does.

All runs, the failures and the limits are [in the repository](https://github.com/AdrianTrill/FirstFault#the-rematch-with-holmesgpt).
