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

import asyncio
import datetime as dt
import importlib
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

from tests.live.scenarios import ASSESSMENT, GUARDRAILS, run_conversation  # noqa: E402

MODELS = ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
SEARCH_QUESTIONS = [
    "What do budgies eat?",
    "How often should a cockatiel's cage be cleaned?",
    "What are current trends in enrichment toys for pet parrots?",
]


async def bench_root(starter, model: str) -> dict:
    agent = starter.agent.root_agent.clone(update={"model": model})
    results = await run_conversation(agent, InMemorySessionService(), ASSESSMENT)
    for turn in GUARDRAILS:
        results += await run_conversation(agent, InMemorySessionService(), [turn])
    latencies = [r.seconds for r in results]
    return {
        "model": model,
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
        f"Run on {today} against Vertex AI (`global` endpoint) with `scripts/bench/benchmark_models.py`.",
        "Latencies are wall-clock seconds per turn from this machine, including tool calls.",
        "",
        "## Root agent",
        "",
        f"One pass of the {len(ASSESSMENT)}-question assessment conversation plus {len(GUARDRAILS)} guardrail checks "
        "(not-found product, off-topic question, prompt injection, order request). A turn passes when the expected "
        "tools are called and the answer contains the required facts and no forbidden content.",
        "",
        "| Model | Turns passed | Assessment turns passed | Median s/turn | Max s/turn |",
        "|---|---|---|---|---|",
    ]
    for r in root_rows:
        lines.append(
            f"| `{r['model']}` | {r['passed']}/{r['total']} | {r['assessment_passed']}/{len(ASSESSMENT)} "
            f"| {r['median_s']:.1f} | {r['max_s']:.1f} |"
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
        "| Model | Answers with sources | Median s | Max s | Avg words |",
        "|---|---|---|---|---|",
    ]
    for r in search_rows:
        lines.append(f"| `{r['model']}` | {r['sourced']}/{r['total']} | {r['median_s']:.1f} | {r['max_s']:.1f} | {r['words']} |")
    path = REPO / "project" / "starter" / "MODEL_BENCHMARK.md"
    path.write_text("\n".join(lines) + "\n")
    return path


async def main() -> None:
    starter = importlib.import_module("starter")
    root_rows = []
    for model in MODELS:
        print(f"root agent: {model} ...", flush=True)
        root_rows.append(await bench_root(starter, model))
        print(f"  {root_rows[-1]['passed']}/{root_rows[-1]['total']} passed, median {root_rows[-1]['median_s']:.1f}s")
    search_rows = []
    for model in MODELS:
        print(f"search agent: {model} ...", flush=True)
        search_rows.append(await bench_search(starter, model))
        print(f"  sources {search_rows[-1]['sourced']}/{search_rows[-1]['total']}, median {search_rows[-1]['median_s']:.1f}s")
    print(f"wrote {write_report(root_rows, search_rows)}")


if __name__ == "__main__":
    asyncio.run(main())
