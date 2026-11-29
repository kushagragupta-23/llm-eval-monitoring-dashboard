---
title: LLM Evaluation & Monitoring Dashboard
emoji: 📊
colorFrom: slate
colorTo: blue
sdk: docker
app_port: 7860
license: mit
pinned: false
---

# LLM Evaluation & Monitoring Dashboard

![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)
![Tests](https://img.shields.io/badge/Pytest-Passing-brightgreen.svg)
![Hugging Face Spaces](https://img.shields.io/badge/HF%20Spaces-Docker%207860-yellow.svg)

![Overview Banner](assets/overview-banner.png)

> **TL;DR:** An open-source **LLMOps Telemetry & CI Regression Gate** (**SQLite/PostgreSQL Eval Ledger + `p95` Latency & Token Cost Aggregator + Live HTML Dashboard**) that automatically catches and blocks silent prompt/model regressions before production release.

---

## Live Demo & Embedded Video

![Live Demo Walkthrough](assets/demo.gif)

<video src="assets/demo.mp4" controls muted playsinline width="100%"></video>

> [Watch / Download Full HD Demo Video (MP4)](assets/demo.mp4)

### Screenshots Gallery
| Live Monitoring Dashboard | Caught Regression Traces |
|---|---|
| ![Dashboard](assets/ss-home.png) | ![Live Traces](assets/ss-demo-run.png) |
| **CI Gate Blocked Release** | **OpenAPI Endpoints (`/docs`)** |
| ![CI Gate](assets/ss-benchmark.png) | ![OpenAPI](assets/ss-swagger-api.png) |

---

## Architecture & CI Regression Gate

```mermaid
flowchart LR
    App["Prompt / Model Run"] -->|POST /telemetry| DB["SQLite / PostgreSQL Eval Ledger"]
    DB --> Agg["p95 Latency + Cost + Pass Rate Aggregator"]
    Agg --> Gate{"CI Regression Gate\n(delta > 5% or p95 > 1200ms)"}
    Gate -->|Pass| Ship["Exit 0: Allow Release"]
    Gate -->|Fail| Block["Exit 1: Block Release + Failed Traces"]
```

---

## Real Regression Caught (`prompt-v1` vs `prompt-v2-unverified`)

| Metric | `prompt-v1` (`qwen2.5:7b-instruct`) | `prompt-v2-unverified` (`qwen2.5:3b-quantized`) | Gate Decision |
|---|---|---|---|
| **Avg Quality Score** | `0.9200` | `0.7100` (**`-0.2100`**) | **BLOCKED** |
| **Pass Rate** | `1.0000` | `0.5000` (**`-0.5000`**) | **BLOCKED** |
| **p95 Latency** | `460.0 ms` | `1450.0 ms` (`> 1200 ms` budget) | **BLOCKED** |
| **10-Run Token Cost** | `$0.0018` | `$0.0029` (`+61%`) | Logged |

**Root Cause Logged:** Switching to a verbose system prompt on a quantized `3b` model dropped citation chunk IDs on 50% of runs (`quality_score: 0.58`) and spiked tail latency to `1450ms`.

---

## API Reference & CLI Gate

| Method & Path | Description |
|---|---|
| `GET /` & `GET /dashboard` | Live LLMOps Monitoring Dashboard with regression banner & failure traces |
| `POST /telemetry` | Ingest an `EvalTelemetryEvent` (`latency_ms`, `tokens`, `cost_usd`, `quality_score`, `passed`) |
| `GET /regression` | Compare `baseline` vs `candidate` prompt/model versions |
| `GET /summary` | Aggregate metrics across all tracked prompt versions + failure count |
| `GET /export` | Export all telemetry runs as structured JSON |

```bash
# Run CI regression gate from CLI (exits with code 1 when regression is detected)
.venv/bin/python src/monitor.py --gate

# Query per-version summary & cost metrics
curl -s http://127.0.0.1:7860/summary
```

---

## 2-Minute Interview Walkthrough
1. **Context:** *"Prompt tweaks and model swaps look harmless in manual spot checks, then break formatting or latency in production."*
2. **Design:** *"I built a SQL telemetry ledger tracking quality, `p95` latency, and token cost per `prompt_version`, plus a `--gate` CLI that blocks CI on >5% drops or >1200ms latency."*
3. **Impact:** *"Caught a `-0.21` quality regression and `1450ms` `p95` spike caused by switching to a quantized 3B model before it shipped."*

---

## Setup & Deployment

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
.venv/bin/uvicorn src.monitor:create_monitor_app --factory --host 0.0.0.0 --port 7860

# Docker / Hugging Face Docker Space (port 7860)
docker build -t llm-eval-monitoring-dashboard .
docker run -p 7860:7860 llm-eval-monitoring-dashboard
```

- **Author & License:** Built by **Kushagra Gupta** · MIT License ([LICENSE](LICENSE)).
