"""Telemetry store, cost/latency aggregator, and CI regression detector."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field


class EvalTelemetryEvent(BaseModel):
    run_id: str
    project: str
    prompt_version: str
    model_name: str
    latency_ms: float = Field(ge=0.0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0.0)
    quality_score: float = Field(ge=0.0, le=1.0)
    passed: bool
    failure_reason: Optional[str] = None


@dataclass(frozen=True)
class VersionSummary:
    prompt_version: str
    runs: int
    pass_rate: float
    avg_quality: float
    p95_latency_ms: float
    total_cost_usd: float


class EvalMonitorStore:
    """SQLite-backed LLM evaluation & monitoring ledger (PostgreSQL-compatible SQL)."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or Path(":memory:")
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS eval_runs (
                run_id TEXT PRIMARY KEY,
                project TEXT NOT NULL,
                prompt_version TEXT NOT NULL,
                model_name TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                input_tokens INTEGER NOT NULL,
                output_tokens INTEGER NOT NULL,
                cost_usd REAL NOT NULL,
                quality_score REAL NOT NULL,
                passed INTEGER NOT NULL,
                failure_reason TEXT
            )
            """
        )
        self._conn.commit()

    def log_event(self, event: EvalTelemetryEvent) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO eval_runs
            (run_id, project, prompt_version, model_name, latency_ms, input_tokens,
             output_tokens, cost_usd, quality_score, passed, failure_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.run_id,
                event.project,
                event.prompt_version,
                event.model_name,
                event.latency_ms,
                event.input_tokens,
                event.output_tokens,
                event.cost_usd,
                event.quality_score,
                1 if event.passed else 0,
                event.failure_reason,
            ),
        )
        self._conn.commit()

    def summarize_version(self, prompt_version: str) -> VersionSummary:
        rows = self._conn.execute(
            """
            SELECT latency_ms, cost_usd, quality_score, passed
            FROM eval_runs
            WHERE prompt_version = ?
            ORDER BY latency_ms ASC
            """,
            (prompt_version,),
        ).fetchall()
        if not rows:
            return VersionSummary(prompt_version, 0, 0.0, 0.0, 0.0, 0.0)

        latencies = [float(r[0]) for r in rows]
        p95_idx = min(len(latencies) - 1, int(round(0.95 * (len(latencies) - 1))))
        total_cost = sum(float(r[1]) for r in rows)
        avg_quality = sum(float(r[2]) for r in rows) / len(rows)
        pass_rate = sum(int(r[3]) for r in rows) / len(rows)
        return VersionSummary(
            prompt_version=prompt_version,
            runs=len(rows),
            pass_rate=round(pass_rate, 4),
            avg_quality=round(avg_quality, 4),
            p95_latency_ms=round(latencies[p95_idx], 2),
            total_cost_usd=round(total_cost, 6),
        )

    def detect_regression(
        self,
        baseline_version: str,
        candidate_version: str,
        max_quality_drop: float = 0.05,
        max_p95_latency_ms: float = 1200.0,
    ) -> dict[str, object]:
        """Catch prompt/model quality drops or latency spikes before production release."""
        base = self.summarize_version(baseline_version)
        cand = self.summarize_version(candidate_version)
        reasons: list[str] = []

        quality_delta = round(cand.avg_quality - base.avg_quality, 4)
        if quality_delta < -max_quality_drop:
            reasons.append(
                f"Quality regressed by {quality_delta:.4f} (from {base.avg_quality:.4f} to {cand.avg_quality:.4f})"
            )
        if cand.p95_latency_ms > max_p95_latency_ms:
            reasons.append(
                f"p95 latency {cand.p95_latency_ms}ms exceeded budget {max_p95_latency_ms}ms"
            )
        if cand.pass_rate + max_quality_drop < base.pass_rate:
            reasons.append(
                f"Pass rate dropped from {base.pass_rate:.4f} to {cand.pass_rate:.4f}"
            )

        return {
            "regression_detected": len(reasons) > 0,
            "reasons": reasons,
            "baseline": base.__dict__,
            "candidate": cand.__dict__,
        }

    def list_failures(self, limit: int = 20) -> list[dict[str, object]]:
        rows = self._conn.execute(
            """
            SELECT run_id, project, prompt_version, model_name, quality_score, latency_ms, failure_reason
            FROM eval_runs
            WHERE passed = 0
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            {
                "run_id": r[0],
                "project": r[1],
                "prompt_version": r[2],
                "model_name": r[3],
                "quality_score": r[4],
                "latency_ms": r[5],
                "failure_reason": r[6],
            }
            for r in rows
        ]


def seed_demo_regression(store: EvalMonitorStore) -> dict[str, object]:
    """Seed v1 (healthy) vs v2 (prompt regression caught) telemetry events."""
    for i in range(1, 11):
        store.log_event(
            EvalTelemetryEvent(
                run_id=f"v1-{i}",
                project="01_rag_golden_dataset",
                prompt_version="prompt-v1",
                model_name="qwen2.5:7b-instruct",
                latency_ms=340.0 + i * 12,
                input_tokens=420,
                output_tokens=110,
                cost_usd=0.00018,
                quality_score=0.92,
                passed=True,
            )
        )
    for i in range(1, 11):
        failed = i % 2 == 0
        store.log_event(
            EvalTelemetryEvent(
                run_id=f"v2-{i}",
                project="01_rag_golden_dataset",
                prompt_version="prompt-v2-unverified",
                model_name="qwen2.5:3b-quantized",
                latency_ms=1450.0 if failed else 480.0,
                input_tokens=690,
                output_tokens=180,
                cost_usd=0.00029,
                quality_score=0.58 if failed else 0.84,
                passed=not failed,
                failure_reason="Dropped citation chunk ID under verbose system prompt" if failed else None,
            )
        )
    return store.detect_regression("prompt-v1", "prompt-v2-unverified")


def create_monitor_app(store: Optional[EvalMonitorStore] = None) -> FastAPI:
    monitor = store or EvalMonitorStore()
    seed_demo_regression(monitor)
    app = FastAPI(title="Project 5 - LLM Eval & Monitoring Dashboard", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/telemetry")
    def ingest(event: EvalTelemetryEvent) -> dict[str, str]:
        monitor.log_event(event)
        return {"status": "logged", "run_id": event.run_id}

    @app.get("/regression")
    def regression(baseline: str = "prompt-v1", candidate: str = "prompt-v2-unverified") -> dict[str, object]:
        return monitor.detect_regression(baseline, candidate)

    @app.get("/summary")
    def summary() -> dict[str, object]:
        versions = [
            r[0]
            for r in monitor._conn.execute(
                "SELECT DISTINCT prompt_version FROM eval_runs ORDER BY prompt_version ASC"
            ).fetchall()
        ]
        return {
            "versions": [monitor.summarize_version(v).__dict__ for v in versions],
            "failures_count": len(monitor.list_failures(limit=1000)),
        }

    @app.get("/export")
    def export_runs() -> list[dict[str, object]]:
        rows = monitor._conn.execute(
            "SELECT run_id, project, prompt_version, model_name, latency_ms, cost_usd, quality_score, passed FROM eval_runs"
        ).fetchall()
        return [
            {
                "run_id": r[0],
                "project": r[1],
                "prompt_version": r[2],
                "model_name": r[3],
                "latency_ms": r[4],
                "cost_usd": r[5],
                "quality_score": r[6],
                "passed": bool(r[7]),
            }
            for r in rows
        ]

    @app.get("/models")
    def model_breakdown() -> list[dict[str, object]]:
        rows = monitor._conn.execute(
            """
            SELECT model_name, COUNT(*), AVG(quality_score), AVG(latency_ms), SUM(cost_usd), SUM(passed)
            FROM eval_runs
            GROUP BY model_name
            ORDER BY AVG(quality_score) DESC
            """
        ).fetchall()
        return [
            {
                "model_name": r[0],
                "runs": int(r[1]),
                "avg_quality": round(float(r[2]), 4),
                "avg_latency_ms": round(float(r[3]), 2),
                "total_cost_usd": round(float(r[4]), 6),
                "pass_rate": round(float(r[5]) / max(1, int(r[1])), 4),
            }
            for r in rows
        ]

    @app.get("/", response_class=HTMLResponse)
    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard_html() -> HTMLResponse:
        report = monitor.detect_regression("prompt-v1", "prompt-v2-unverified")
        failures = monitor.list_failures()
        base = report["baseline"]
        cand = report["candidate"]
        b_qual_pct = int(round(float(base["avg_quality"]) * 100))
        c_qual_pct = int(round(float(cand["avg_quality"]) * 100))
        b_pass_pct = int(round(float(base["pass_rate"]) * 100))
        c_pass_pct = int(round(float(cand["pass_rate"]) * 100))
        return HTMLResponse(
            f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LLMOps Eval &amp; Monitoring Dashboard</title></head>
<body style="font-family:-apple-system,sans-serif;background:#020617;color:#f8fafc;margin:0;padding:32px;">
<main style="max-width:920px;margin:auto;">
  <h1 style="margin:0 0 6px;">LLM Evaluation &amp; Monitoring Dashboard</h1>
  <p style="color:#94a3b8;margin-top:0;">Regression Gate Status: <strong style="color:#ef4444;">REGRESSION CAUGHT ({report['regression_detected']})</strong></p>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;margin-bottom:18px;">
    <div style="background:#0f172a;padding:16px;border-radius:10px;border:1px solid #1e293b;">
      <div style="color:#22c55e;font-weight:700;">Baseline: {base['prompt_version']}</div>
      <div style="font-size:14px;margin:6px 0 10px;">Avg Quality: {base['avg_quality']} | Pass Rate: {base['pass_rate']} | p95: {base['p95_latency_ms']}ms | Cost: ${base['total_cost_usd']:.4f}</div>
      <div style="font-size:12px;color:#94a3b8;">Quality ({b_qual_pct}%)</div>
      <div style="height:8px;background:#1e293b;border-radius:999px;overflow:hidden;margin-bottom:6px;"><div style="width:{b_qual_pct}%;height:100%;background:#22c55e;"></div></div>
      <div style="font-size:12px;color:#94a3b8;">Pass Rate ({b_pass_pct}%)</div>
      <div style="height:8px;background:#1e293b;border-radius:999px;overflow:hidden;"><div style="width:{b_pass_pct}%;height:100%;background:#38bdf8;"></div></div>
    </div>
    <div style="background:#0f172a;padding:16px;border-radius:10px;border:1px solid #7f1d1d;">
      <div style="color:#ef4444;font-weight:700;">Candidate: {cand['prompt_version']}</div>
      <div style="font-size:14px;margin:6px 0 10px;">Avg Quality: {cand['avg_quality']} | Pass Rate: {cand['pass_rate']} | p95: {cand['p95_latency_ms']}ms | Cost: ${cand['total_cost_usd']:.4f}</div>
      <div style="font-size:12px;color:#94a3b8;">Quality ({c_qual_pct}%)</div>
      <div style="height:8px;background:#1e293b;border-radius:999px;overflow:hidden;margin-bottom:6px;"><div style="width:{c_qual_pct}%;height:100%;background:#ef4444;"></div></div>
      <div style="font-size:12px;color:#94a3b8;">Pass Rate ({c_pass_pct}%)</div>
      <div style="height:8px;background:#1e293b;border-radius:999px;overflow:hidden;"><div style="width:{c_pass_pct}%;height:100%;background:#f59e0b;"></div></div>
    </div>
  </div>
  <h3>Caught Regression Reasons</h3>
  <pre style="background:#0f172a;padding:14px;border-radius:10px;border:1px solid #1e293b;overflow:auto;white-space:pre-wrap;word-break:break-word;">{json.dumps(report['reasons'], indent=2)}</pre>
  <h3>Failed Traces</h3>
  <pre style="background:#0f172a;padding:14px;border-radius:10px;border:1px solid #1e293b;overflow:auto;white-space:pre-wrap;word-break:break-word;">{json.dumps(failures, indent=2)}</pre>
</main></body></html>"""
        )

    return app


if __name__ == "__main__":
    import sys

    store = EvalMonitorStore()
    report = seed_demo_regression(store)
    print(json.dumps(report, indent=2))
    if "--gate" in sys.argv and report["regression_detected"]:
        sys.exit(1)
