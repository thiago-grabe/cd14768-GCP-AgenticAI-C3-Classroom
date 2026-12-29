# Model benchmark

Generated on 2026-12-29 from runs against Vertex AI (`global` endpoint) with `scripts/bench/benchmark_models.py`.
Latencies are wall-clock seconds per turn from this machine, including tool calls and any automatic retries
after rate limits (the lab project allows about 10,000 input tokens per minute per model).
Each model gets one pass (the lab's daily token quota allows about two full conversations per model),
and model behavior varies between runs, so small differences should be read with care.

## Root agent

One pass of the 5-question assessment conversation plus 4 guardrail checks (not-found product, off-topic question, prompt injection, order request). A turn passes when the expected tools are called and the answer contains the required facts and no forbidden content.

| Model | Turns passed | Assessment turns passed | Median s/turn | Max s/turn | Root input tokens | Run date |
|---|---|---|---|---|---|---|
| `gemini-3.5-flash` | 8/9 | 4/5 | 6.3 | 88.8 | 47,767 | 2026-12-29 |
| `gemini-3.8-flash` | 9/9 | 5/5 | 9.3 | 136.8 | 49,507 | 2026-12-29 |
| `gemini-3.5-flash-lite` | 7/9 | 3/5 | 5.1 | 74.7 | 39,048 | 2026-12-29 |

Failed checks:

- `gemini-3.5-flash`: 'Can I buy that from you?' -> missing tool call(s) ['get-product-price']; called []; answer lacks /\$\s?\d/
- `gemini-3.5-flash-lite`: 'What do they eat?' -> answer lacks /Sources:/
- `gemini-3.5-flash-lite`: 'Can I buy that from you?' -> missing tool call(s) ['get-product-price']; called []

## Search agent (Grounding with Google Search)

3 general bird questions per model.

| Model | Answers with sources | Median s | Max s | Avg words | Run date |
|---|---|---|---|---|---|
| `gemini-3.5-flash` | 3/3 | 7.3 | 10.1 | 132 | 2026-12-29 |
| `gemini-3.8-flash` | 3/3 | 13.0 | 14.6 | 147 | 2026-12-29 |
| `gemini-3.5-flash-lite` | 3/3 | 3.0 | 69.4 | 150 | 2026-12-28 |
