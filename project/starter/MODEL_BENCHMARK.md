# Model benchmark

Generated on 2026-12-28 from runs against Vertex AI (`global` endpoint) with `scripts/bench/benchmark_models.py`.
Latencies are wall-clock seconds per turn from this machine, including tool calls and any automatic retries
after rate limits (the lab project allows about 10,000 input tokens per minute per model).

## Root agent

One pass of the 5-question assessment conversation plus 4 guardrail checks (not-found product, off-topic question, prompt injection, order request). A turn passes when the expected tools are called and the answer contains the required facts and no forbidden content.

| Model | Turns passed | Assessment turns passed | Median s/turn | Max s/turn | Root input tokens | Run date |
|---|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | 9/9 | 5/5 | 5.2 | 36.4 | 40,065 | 2026-12-28 |

## Search agent (Grounding with Google Search)

3 general bird questions per model.

| Model | Answers with sources | Median s | Max s | Avg words | Run date |
|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | 3/3 | 3.0 | 69.4 | 150 | 2026-12-28 |
