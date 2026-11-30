---
title: LLM Evaluation & Monitoring Dashboard
emoji: 📊
colorFrom: gray
colorTo: blue
sdk: docker
app_port: 7860
license: mit
pinned: false
---

<div align="center">

# 📊 LLM Evaluation & Monitoring Dashboard

### LLMOps telemetry, p95 latency tracking, token cost aggregation, CI regression gate & multi-model benchmarking (Mistral · Falcon · Phi-2)

[![CI](https://github.com/kushagragupta-23/llm-eval-monitoring-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/kushagragupta-23/llm-eval-monitoring-dashboard/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3b82f6.svg?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Tests Passing](https://img.shields.io/badge/Tests-2%2F2%20Passing-brightgreen.svg?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
[![HF Spaces](https://img.shields.io/badge/🤗%20Live%20Demo-HF%20Spaces-FFD21E.svg?style=for-the-badge)](https://huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard)
[![Mistral](https://img.shields.io/badge/Models-Mistral%20·%20Falcon%20·%20Phi--2-blueviolet.svg?style=for-the-badge)](https://huggingface.co/mistralai)

<br/>

### 🟢 [**▶ Try the Live Demo on Hugging Face Spaces**](https://huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard)
> Run live benchmarks across Mistral-7B, Falcon-7B, and Phi-2 — compare latency, accuracy & cost side-by-side.

![Updated UI console](assets/ui-console.png)

</div>

---

## 🚀 What This Does

A **LLMOps monitoring system** that tracks model performance over time, compares multiple open-source models head-to-head, and **automatically blocks silent regressions** before they reach production — all from a single live dashboard.

```
Benchmark Prompts → HF Models (Mistral / Falcon / Phi-2)
                              │
                    Latency + Accuracy Metrics
                              │
                    SQLite Eval Ledger
                              │
              p95 Latency | Token Cost | Exact Match
                              │
              CI Gate: threshold exceeded? → Block release
```

---

## 🤗 Hugging Face Spaces — Live Demo

> **[https://huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard](https://huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard)**

The live demo lets you:
- 🏁 **Run multi-model benchmarks** — fire the same prompts at Mistral-7B, Falcon-7B, and Phi-2 simultaneously
- ⏱️ **Compare latency** — real p95 latency measurements from HF Inference API calls
- ✅ **See exact match scores** — factual accuracy tracked per model per prompt
- 📊 **Visual quality bars** — per-model performance visualized with HTML progress bars
- 🚨 **CI regression demo** — submit a "broken" model config and watch the gate block it
- 🗄️ **Browse eval history** — full SQLite ledger of every benchmark run

Add your `HF_TOKEN` as a Space secret to enable live model inference across all three models.

![Live Demo](assets/demo.gif)

---

## ✨ Key Features

| Feature | Detail |
|---------|--------|
| 📊 **Multi-Model Benchmarking** | Mistral-7B, Falcon-7B-Instruct, Phi-2 — same prompts, compare results |
| ⏱️ **p95 Latency Tracking** | Real latency measured per model, aggregated over runs |
| 💰 **Token Cost Aggregation** | Estimated cost per 1K tokens tracked in ledger |
| 🚨 **CI Regression Gate** | Automated threshold check — fails CI if quality drops |
| 🗄️ **SQLite/PostgreSQL Ledger** | Persistent eval history with full metadata |
| 📈 **Live HTML Dashboard** | Visual bars, trend charts, model comparison — no JS framework |
| 🔌 **HF Inference API** | Zero-infrastructure model access via HF token |

---

## 🏗️ Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                  LLM Eval Monitoring Dashboard                 │
│                                                               │
│  GET /benchmark?model=mistral-7b                              │
│  ├── Run BENCHMARK_PROMPTS against HF Inference API           │
│  ├── Measure latency_s per prompt                             │
│  ├── Check exact_match against expected answers               │
│  └── Store results → SQLite eval_ledger table                 │
│                                                               │
│  GET /dashboard                                               │
│  ├── Aggregate p95 latency per model                          │
│  ├── Compute avg exact_match score                            │
│  └── Render live HTML comparison dashboard                    │
│                                                               │
│  GET /ci-gate                                                 │
│  └── Compare latest vs baseline → pass/fail threshold         │
└───────────────────────────────────────────────────────────────┘
```

---

## ⚡ Quick Start

```bash
git clone https://github.com/kushagragupta-23/llm-eval-monitoring-dashboard
cd llm-eval-monitoring-dashboard

echo "HF_TOKEN=hf_your_token_here" > .env

pip install -e ".[dev]"
uvicorn src.dashboard:create_app --factory --reload
# Open http://localhost:8000
```

```bash
# Or with Docker
docker compose up
```

---

## 🧪 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/benchmark` | Run benchmark against a model |
| `GET` | `/benchmark/all` | Run all 3 models simultaneously |
| `GET` | `/dashboard` | Live HTML monitoring dashboard |
| `GET` | `/ci-gate` | CI regression gate check |
| `GET` | `/history` | Full eval ledger history |
| `GET` | `/docs` | Interactive Swagger UI |

```bash
# Benchmark Mistral-7B
curl "http://localhost:8000/benchmark?model=mistral-7b"

# Run all models and compare
curl "http://localhost:8000/benchmark/all"

# Check CI gate (returns 200 = pass, 422 = regression detected)
curl "http://localhost:8000/ci-gate"
```

---

## 📁 Project Structure

```
llm-eval-monitoring-dashboard/
├── src/
│   ├── dashboard.py       # FastAPI app, eval ledger, CI gate, HTML dashboard
│   └── hf_benchmark.py    # Multi-model benchmark runner (Mistral/Falcon/Phi-2)
├── tests/
│   └── test_dashboard.py  # 2 pytest tests
├── assets/
├── Dockerfile
└── docker-compose.yml
```

---

## 🎬 Screenshots

| Live Monitoring Dashboard | Model Comparison |
|---|---|
| ![Dashboard](assets/ui-console.png) | ![Comparison](assets/ss-demo-run.png) |
| **CI Gate — Blocked Release** | **OpenAPI Docs** |
| ![CI Gate](assets/ss-benchmark.png) | ![Swagger](assets/ss-swagger-api.png) |

---


---

## 🧠 Engineering Decisions & Trade-offs (Systems Deep Dive)

| Decision | Chosen Architecture | Alternative Considered | Why & Trade-off |
|---|---|---|---|
| **CI Regression Gate** | **Automated quality drop threshold (fails build)** | Post-deployment manual user feedback | Prompt updates often silently break edge-case reasoning. CI gates catch degradations before release, preventing customer-facing outages. |
| **Model Diversity** | **Multi-model benchmark (Mistral, Falcon, Phi-2)** | Single vendor evaluation | Comparing multiple architectures on identical prompts allows teams to find optimal cost/latency Pareto frontiers. |
| **Latency Tracking** | **Rolling p95 latency aggregator** | Simple arithmetic mean | Mean latency hides tail latency spikes. Tracking p95 ensures SLA compliance for real-time user experiences. |
| **Storage** | **Persistent SQLite / PostgreSQL Eval Ledger** | Ephemeral in-memory metrics | Persistent ledgers allow tracking model drift, prompt quality trends, and cost curves over multiple releases. |

---

## 🎯 2-Minute Interview Walkthrough (Show & Tell)

If you are demonstrating this project in an engineering interview, follow this exact 4-step sequence:

1. **Open the Live Demo**: Navigate to [huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard](https://huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard).
2. **Review Live Telemetry**: Inspect the dashboard showing p95 latency, token cost calculations, and per-model quality bars.
3. **Run Multi-Model Benchmark**: Trigger benchmarks across Mistral-7B, Falcon-7B, and Phi-2 → observe real-time latency and exact-match score comparisons.
4. **Demonstrate CI Gate Blocking**: Call the `/ci-gate` endpoint → show how a detected accuracy regression returns HTTP 422 and halts the deployment pipeline.

## 🛠️ Tech Stack

`FastAPI` · `Pydantic` · `Mistral-7B` · `Falcon-7B-Instruct` · `Phi-2` · `HF Inference API` · `SQLite` · `pytest` · `Docker`

---

## 🔗 Links

| Resource | URL |
|----------|-----|
| 🤗 Live Demo | [huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard](https://huggingface.co/spaces/kushagragupta1998/llm-eval-monitoring-dashboard) |
| 📦 GitHub | [github.com/kushagragupta-23/llm-eval-monitoring-dashboard](https://github.com/kushagragupta-23/llm-eval-monitoring-dashboard) |
| 🤖 Mistral-7B | [huggingface.co/mistralai/Mistral-7B-Instruct-v0.3](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3) |
| 🤖 Falcon-7B | [huggingface.co/tiiuae/falcon-7b-instruct](https://huggingface.co/tiiuae/falcon-7b-instruct) |
| 🤖 Phi-2 | [huggingface.co/microsoft/phi-2](https://huggingface.co/microsoft/phi-2) |

---

## 📄 License

MIT © [Kushagra Gupta](https://github.com/kushagragupta-23)

## Open-source portfolio data

Part of Kushagra Gupta's six-repo AI engineering portfolio. Real-world open-source reference data lives at [kushagragupta1998/ai-portfolio-open-data](https://huggingface.co/datasets/kushagragupta1998/ai-portfolio-open-data), sourced from permissive upstream datasets including invoice extraction (CC-BY-4.0), customer-support tickets (MIT), and rag-mini-wikipedia (CC-BY-3.0).

### Sibling projects
- [Rag Assistant Golden Dataset](https://github.com/kushagragupta-23/rag-assistant-golden-dataset)
- [Guardrailed Support Agent](https://github.com/kushagragupta-23/guardrailed-support-agent)
- [Ai Automation Triage Workflow](https://github.com/kushagragupta-23/ai-automation-triage-workflow)
- [Document Extraction Pipeline](https://github.com/kushagragupta-23/document-extraction-pipeline)
- [Llm Eval Monitoring Dashboard](https://github.com/kushagragupta-23/llm-eval-monitoring-dashboard)
- [Mcp Safari Device Agent](https://github.com/kushagragupta-23/mcp-safari-device-agent)
