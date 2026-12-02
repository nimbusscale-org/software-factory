# Eval frameworks: Inspect AI and DeepEval for role evals

2026-12-01. A record of what the two frameworks offered on this date, read from their docs, PyPI
and GitHub, for issue #175. It isn't kept up to date.

## The question

Issue #175 asks whether role evals should be plain pytest tests with our own judge helper, or use a
framework. A role eval runs the real role in the SFE, through the Claude Agent SDK's `query`, on a
throwaway git repo per case. Each case has graders, each a true or false statement that a cheap
judge model checks against the role's result. Each case runs 3 times, and each eval run saves its
results with the factory version.

The two frameworks the issue names are Inspect AI and DeepEval.

## Inspect AI

[Inspect AI](https://inspect.aisi.org.uk/) is the UK AI Security Institute's eval framework, in the
`inspect_ai` package.

- **Running our role.** A solver is any async function, so it can call `query` itself
  ([custom agents](https://inspect.aisi.org.uk/agent-custom.html)). Inspect needs a sandbox only when
  a tool or scorer calls `sandbox()` ([sandboxing](https://inspect.aisi.org.uk/sandboxing.html)).
- **Its agent features assume it owns the model calls.** The in-process agent bridge patches the
  Python OpenAI and Anthropic client libraries
  ([agent bridge](https://inspect.aisi.org.uk/agent-bridge.html)). The Agent SDK starts a separate
  `claude` CLI process, which the patch doesn't reach. The sandbox bridge and `inspect_swe`'s
  `claude_code()` agent both run in a container Inspect manages
  ([claude_code](https://meridianlabs-ai.github.io/inspect_swe/claude_code.html)). `claude_code()`
  takes Claude Code CLI options, not the SDK options a role is built from, such as its permission
  rules and result schema.
- **Scoring.** A scorer can return one value per grader
  ([multiple scorers](https://inspect.aisi.org.uk/multiple-scorers.html)). `model_graded_qa()` takes
  our own judge prompt and model, and several judges can vote
  ([model graded](https://inspect.aisi.org.uk/model-graded.html)). `Epochs(3, reducer)` runs each
  sample 3 times and combines the scores
  ([metrics](https://inspect.aisi.org.uk/metrics.html#reducing-epochs)).
- **Logs.** Each eval run writes a compressed `.eval` file, and `inspect view` browses them
  ([log viewer](https://inspect.aisi.org.uk/log-viewer.html)). A run can carry metadata, such as a
  version string ([options](https://inspect.aisi.org.uk/options.html)). There's no built-in
  comparison of two runs. The docs point to the Python API and dataframes for that.
- **Cost.** Inspect works out cost from the token use it records itself
  ([limits](https://inspect.aisi.org.uk/setting-limits.html#model-cost)). The docs show no way to add
  token use from calls made outside it, so a role's cost would have to go in sample metadata by hand.
- **pytest.** Inspect has its own CLI, `inspect eval`, and a Python `eval()` function. Its docs don't
  mention pytest.
- **Weight.** MIT license, local only, no account. Still version 0.3.x, with 114 releases in 2026.
  38 required dependencies. A clean install was 79 packages and 232 MB.

## DeepEval

[DeepEval](https://deepeval.com/) is Confident AI's eval framework, in the `deepeval` package.

- **Running our role.** A test is a pytest test that builds an `LLMTestCase` from any code's result
  and calls `assert_test(test_case, metrics)`
  ([unit testing](https://deepeval.com/docs/evaluation-unit-testing-in-ci-cd)). `deepeval test run`
  wraps pytest. Plain `pytest` works, though the docs advise against it. There's no Claude Agent SDK
  support on deepeval.com.
- **Scoring.** G-Eval judges plain-English criteria, and `strict_mode` makes the score 1 or 0
  ([G-Eval](https://deepeval.com/docs/metrics-llm-evals)). A custom metric can run any code,
  including our own judge call ([custom metrics](https://deepeval.com/docs/metrics-custom)). Claude
  models can be the judge ([Anthropic](https://deepeval.com/integrations/models/anthropic)).
- **Repeats.** `-r N` runs each case N times
  ([flags](https://deepeval.com/docs/evaluation-flags-and-configs)). The docs describe no way to
  combine the repeats, such as "2 of 3 passed".
- **Results.** Each eval run is saved locally as JSON, or in SQLite. A run can hold a dict of
  settings, where a version string fits, and the judge's cost in dollars
  ([local storage](https://deepeval.com/docs/evaluation-local-backend-storage)). `deepeval inspect`
  shows one run in the terminal. Comparing runs is a feature of Confident AI's cloud, whose free tier
  allows 5 test runs a week and whose paid plans start at $200 a month
  ([pricing](https://www.confident-ai.com/pricing)).
- **Telemetry.** On by default, sent to PostHog, including your IP address. Setting
  `DEEPEVAL_TELEMETRY_OPT_OUT=1` turns it off ([privacy](https://deepeval.com/docs/data-privacy)).
- **Weight.** Apache-2.0, version 4.3.7, 60 releases in 2026, some with breaking changes. About 30
  dependencies, including openai, posthog, grpcio, opentelemetry and five pytest plugins. Most of
  its metrics are for RAG and chat apps.

## What each would give the factory

Neither framework can see inside a role run. The role's model calls happen in the `claude` process
the SDK starts, in our container. So the features that depend on seeing those calls don't apply:
Inspect's bridge, its `claude_code()` agent and its cost tracking, and DeepEval's tracing.

What's left is the same in both: run each case N times, ask a judge about each grader, and save the
results to a file. That's a small amount of our own code on top of the pytest setup the `claude`
marker and `tools/test-in-sfe.sh` already give.

The one thing a framework would add is Inspect's log viewer. Neither framework compares two eval
runs locally, which is the main thing #175 asks results to do.

`claude plugin eval`, which runs the docs evals in `evals/docs/`, has graders, repeats and a
majority vote too. It runs a plain Claude Code session with plugins, not a role as the factory runs
it, so it can't test the role as a whole.

## Ideas worth taking

- Inspect's scorer returns one value per grader, and its epoch reducers name how repeats combine,
  such as "most runs pass" or "at least 2 of 3".
- DeepEval's `expectations` are "must" and "must not" statements a judge checks one at a time, the
  same shape as our graders.
- DeepEval saves the judge's cost with every eval run, apart from the cost of the thing under test.
