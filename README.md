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

![Overview Banner](assets/overview-banner.png)

Open-source LLMOps telemetry store, `p95` latency & token cost tracker, live dashboard, and **CI Regression Gate** (`src/monitor.py --gate`) ready for Hugging Face Spaces.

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

## Architecture & Regression Gate

```mermaid
flowchart LR
    App["Prompt / Model Run"] -->|POST /telemetry| DB["SQLite / PostgreSQL Eval Ledger"]
    DB --> Agg["p95 Latency + Cost + Quality Aggregator"]
    Agg --> Gate{"CI Regression Gate\n(delta > 5% or p95 > 1200ms)"}
    Gate -->|Pass| Ship["Allow Release"]
    Gate -->|Fail| Block["Exit Code 1 + Failed Traces"]
```

## Regression Caught (`prompt-v1` vs `prompt-v2-unverified`)

| Metric | `prompt-v1` (`qwen2.5:7b-instruct`) | `prompt-v2-unverified` (`qwen2.5:3b-quantized`) | Gate Decision |
|---|---|---|---|
| **Avg Quality** | `0.9200` | `0.7100` (`-0.2100`) | **BLOCKED** |
| **Pass Rate** | `1.0000` | `0.5000` | **BLOCKED** |
| **p95 Latency** | `460.0 ms` | `1450.0 ms` (`> 1200 ms`) | **BLOCKED** |

## 2-Minute Interview Walkthrough
1. **Problem:** Swapping to a smaller quantized model (`3b`) or editing a system prompt silently broke citation formatting and spiked tail latency.
2. **Solution:** Logged every run's tokens, cost, latency, and quality score to SQL and wired `detect_regression()` as a CLI & CI quality gate (`python src/monitor.py --gate`).
3. **Proof:** Caught a `-0.21` quality drop and `1450ms` `p95` latency spike automatically (`tests/test_monitor.py`).

## Run Locally, Docker, or Hugging Face Spaces
```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
.venv/bin/uvicorn src.monitor:create_monitor_app --factory --host 0.0.0.0 --port 7860
```
