"""HF Inference API integration for LLM Eval Monitoring Dashboard.

Runs benchmark prompts against HF-hosted models and records latency/quality metrics.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


def _load_token() -> str | None:
    token = os.getenv("HF_TOKEN")
    if token:
        return token
    env_file = Path(__file__).resolve().parents[1] / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("HF_TOKEN="):
                return line.split("=", 1)[1].strip()
    return None


HF_TOKEN = _load_token()

EVAL_MODELS = {
    "mistral-7b": "https://api-inference.huggingface.co/models/mistralai/Mistral-7B-Instruct-v0.3",
    "falcon-7b": "https://api-inference.huggingface.co/models/tiiuae/falcon-7b-instruct",
    "phi-2": "https://api-inference.huggingface.co/models/microsoft/phi-2",
}

BENCHMARK_PROMPTS = [
    {"id": "factual", "prompt": "What is the capital of France?", "expected": "Paris"},
    {"id": "reasoning", "prompt": "If a train travels 60 mph for 2 hours, how far does it go?", "expected": "120 miles"},
    {"id": "summarize", "prompt": "Summarize in one sentence: AI is transforming industries.", "expected": None},
]


def _call_model(url: str, prompt: str, max_tokens: int = 100) -> tuple[str, float]:
    """Returns (generated_text, latency_seconds)."""
    if not HF_TOKEN:
        return "[HF_TOKEN not set]", 0.0
    payload = json.dumps({
        "inputs": prompt,
        "parameters": {"max_new_tokens": max_tokens, "return_full_text": False},
    }).encode()
    req = urllib.request.Request(
        url, data=payload,
        headers={"Authorization": f"Bearer {HF_TOKEN}", "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            latency = time.perf_counter() - t0
            text = result[0].get("generated_text", "") if isinstance(result, list) else str(result)
            return text.strip(), round(latency, 3)
    except Exception as exc:  # noqa: BLE001
        return f"[error] {exc}", round(time.perf_counter() - t0, 3)


def run_benchmark(model_key: str = "mistral-7b") -> list[dict]:
    """Run all benchmark prompts against a model and return results."""
    url = EVAL_MODELS.get(model_key)
    if not url:
        return [{"error": f"Unknown model key: {model_key}"}]
    results = []
    for item in BENCHMARK_PROMPTS:
        output, latency = _call_model(url, item["prompt"])
        exact_match = (
            item["expected"].lower() in output.lower()
            if item["expected"] else None
        )
        results.append({
            "id": item["id"],
            "model": model_key,
            "prompt": item["prompt"],
            "output": output[:300],
            "latency_s": latency,
            "exact_match": exact_match,
        })
    return results


def run_all_models() -> dict[str, list[dict]]:
    """Run benchmarks across all configured models."""
    return {model: run_benchmark(model) for model in EVAL_MODELS}
