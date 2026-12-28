"""Ping each candidate Gemini model on the global endpoint and report latency.

Uses the isolated credentials exported by scripts/gcp/env.sh. One tiny request
per model (a few tokens each).
"""

from __future__ import annotations

import os
import time

from google import genai
from google.genai import types

MODELS = ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]


def main() -> None:
    project = os.environ["GOOGLE_CLOUD_PROJECT"]
    client = genai.Client(vertexai=True, project=project, location="global")
    for model in MODELS:
        start = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model,
                contents="Reply with the single word OK.",
                config=types.GenerateContentConfig(max_output_tokens=256),
            )
            text = (response.text or "").strip().replace("\n", " ")[:40]
            print(f"ok    {model:24s} {time.perf_counter() - start:5.2f}s  {text!r}")
        except Exception as error:  # report every model, even when one fails
            print(f"FAIL  {model:24s} {type(error).__name__}: {str(error)[:160]}")


if __name__ == "__main__":
    main()
