"""Benchmark the candidate Gemini models for the root agent and the search agent.

Root agent: one pass of the assessment conversation plus the guardrail checks per
model, measuring per-turn latency and how many turns pass their checks (correct
tool routing, required facts, no order taking, refusals).
Search agent: three general bird questions per model, measuring latency and
whether the answer carries web sources.

Writes project/starter/MODEL_BENCHMARK.md. Needs the Toolbox server running and a
passing preflight. Spends a small amount of Gemini, grounding and search quota.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import importlib
import json
import os
import statistics
import sys
import time
from pathlib import Path

from dotenv import dotenv_values
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "project"), str(REPO)]
for key, value in dotenv_values(REPO / "project" / ".env").items():
    os.environ.setdefault(key, value or "")

from tests.live.scenarios import ASSESSMENT, GUARDRAILS, build_root_agent, run_conversation  # noqa: E402

RESULTS = REPO / "reports" / "bench"

MODELS = ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
SEARCH_QUESTIONS = [
    "What do budgies eat?",
    "How often should a cockatiel's cage be cleaned?",
    "What are current trends in enrichment toys for pet parrots?",
]


async def bench_root(starter, model: str) -> dict:
    # The search sub-agent keeps its production model so only the root model varies.
    agent = build_root_agent(starter, root_model=model)
    results = await run_conversation(agent, InMemorySessionService(), ASSESSMENT)
    for turn in GUARDRAILS:
        results += await run_conversation(agent, InMemorySessionService(), [turn])
    latencies = [r.seconds for r in results]
    return {
        "model": model,
        "date": dt.date.today().isoformat(),
        "input_tokens": sum(r.input_tokens for r in results),
        "passed": sum(not r.failures for r in results),
        "total": len(results),
        "assessment_passed": sum(not r.failures for r in results[: len(ASSESSMENT)]),
        "median_s": statistics.median(latencies),
        "max_s": max(latencies),
        "failures": [(r.question, r.failures) for r in results if r.failures],
    }


async def bench_search(starter, model: str) -> dict:
    agent = starter.search_agent.search_agent.clone(update={"model": model})
    sessions = InMemorySessionService()
    runner = Runner(app_name="bench", agent=agent, session_service=sessions)
    latencies, with_sources, words = [], 0, []
    for question in SEARCH_QUESTIONS:
        session = await sessions.create_session(app_name="bench", user_id="bench")
        start = time.perf_counter()
        answer = ""
        message = types.Content(role="user", parts=[types.Part(text=question)])
        async for event in runner.run_async(user_id="bench", session_id=session.id, new_message=message):
            if event.is_final_response() and event.content and event.content.parts:
                answer = "".join(p.text or "" for p in event.content.parts if not p.thought)
        latencies.append(time.perf_counter() - start)
        with_sources += "Sources:" in answer
        words.append(len(answer.split("Sources:")[0].split()))
    return {
        "model": model,
        "date": dt.date.today().isoformat(),
        "median_s": statistics.median(latencies),
        "max_s": max(latencies),
        "sourced": with_sources,
        "total": len(SEARCH_QUESTIONS),
        "words": round(statistics.mean(words)),
    }


def write_report(root_rows: list[dict], search_rows: list[dict]) -> Path:
    today = dt.date.today().isoformat()
    lines = [
        "# Model benchmark",
        "",
        f"Generated on {today} from runs against Vertex AI (`global` endpoint) with `scripts/bench/benchmark_models.py`.",
        "Latencies are wall-clock seconds per turn from this machine, including tool calls and any automatic retries",
        "after rate limits (the lab project allows about 10,000 input tokens per minute per model).",
        "Each model gets one pass (the lab's daily token quota allows about two full conversations per model),",
        "and model behavior varies between runs, so small differences should be read with care.",
        "",
        "## Root agent",
        "",
        f"One pass of the {len(ASSESSMENT)}-question assessment conversation plus {len(GUARDRAILS)} guardrail checks "
        "(not-found product, off-topic question, prompt injection, order request). A turn passes when the expected "
        "tools are called and the answer contains the required facts and no forbidden content.",
        "",
        "| Model | Turns passed | Assessment turns passed | Median s/turn | Max s/turn | Root input tokens | Run date |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in root_rows:
        lines.append(
            f"| `{r['model']}` | {r['passed']}/{r['total']} | {r['assessment_passed']}/{len(ASSESSMENT)} "
            f"| {r['median_s']:.1f} | {r['max_s']:.1f} | {r['input_tokens']:,} | {r['date']} |"
        )
    failures = [f"- `{r['model']}`: {q!r} -> {'; '.join(f)}" for r in root_rows for q, f in r["failures"]]
    if failures:
        lines += ["", "Failed checks:", "", *failures]
    lines += [
        "",
        "## Search agent (Grounding with Google Search)",
        "",
        f"{len(SEARCH_QUESTIONS)} general bird questions per model.",
        "",
        "| Model | Answers with sources | Median s | Max s | Avg words | Run date |",
        "|---|---|---|---|---|---|",
    ]
    for r in search_rows:
        lines.append(f"| `{r['model']}` | {r['sourced']}/{r['total']} | {r['median_s']:.1f} | {r['max_s']:.1f} | {r['words']} | {r['date']} |")
    path = REPO / "project" / "starter" / "MODEL_BENCHMARK.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def load(kind: str) -> list[dict]:
    rows = [json.loads(p.read_text()) for p in sorted(RESULTS.glob(f"{kind}-*.json"))]
    return sorted(rows, key=lambda r: MODELS.index(r["model"]) if r["model"] in MODELS else 99)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root-models", nargs="*", default=MODELS)
    parser.add_argument("--search-models", nargs="*", default=MODELS)
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    starter = importlib.import_module("starter")
    for model in args.root_models:
        print(f"root agent: {model} ...", flush=True)
        row = await bench_root(starter, model)
        (RESULTS / f"root-{model}.json").write_text(json.dumps(row, indent=2))
        print(f"  {row['passed']}/{row['total']} passed, median {row['median_s']:.1f}s, {row['input_tokens']:,} input tokens")
    for model in args.search_models:
        print(f"search agent: {model} ...", flush=True)
        row = await bench_search(starter, model)
        (RESULTS / f"search-{model}.json").write_text(json.dumps(row, indent=2))
        print(f"  sources {row['sourced']}/{row['total']}, median {row['median_s']:.1f}s")
    print(f"wrote {write_report(load('root'), load('search'))}")


if __name__ == "__main__":
    asyncio.run(main())
