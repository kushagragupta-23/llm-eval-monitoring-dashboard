# Data Provenance

- Telemetry seed: `seed_demo_regression()` in `src/monitor.py` — deterministic synthetic prompt-v1/v2 events for regression-gate demos.
- Runtime store: SQLite via `EvalMonitorStore`; users can ingest their own telemetry through `/telemetry`.
- Open-source reference data: [`kushagragupta1998/ai-portfolio-open-data`](https://huggingface.co/datasets/kushagragupta1998/ai-portfolio-open-data) can be used for additional eval experiments.
- No external dataset is required at runtime.
