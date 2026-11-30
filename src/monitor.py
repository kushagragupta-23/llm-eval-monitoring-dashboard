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

    @app.get("/regression/check")
    def run_check() -> dict[str, object]:
        return monitor.detect_regression("prompt-v1", "prompt-v2-unverified")

    @app.post("/simulate/traffic")
    def simulate_traffic() -> dict[str, object]:
        import random
        for p in ["prompt-v1", "prompt-v2-unverified"]:
            monitor.record_eval(
                prompt_version=p,
                latency_ms=round(random.uniform(90.0, 320.0), 2),
                cost_usd=0.00045,
                quality_score=round(random.uniform(0.72, 0.98), 3),
                passed=random.choice([True, True, False]),
                model_name="mistral-7b-instruct",
            )
        return monitor.detect_regression("prompt-v1", "prompt-v2-unverified")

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
        raw_html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>LLM Evaluation &amp; Monitoring Dashboard · 3D Telemetry Hub</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">
  <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
  <style>
    :root {
      --bg: #030712;
      --card-bg: rgba(15, 23, 42, 0.78);
      --card-border: rgba(56, 189, 248, 0.25);
      --card-border-glow: rgba(56, 189, 248, 0.55);
      --primary: #38bdf8;
      --primary-glow: rgba(56, 189, 248, 0.4);
      --danger: #ef4444;
      --success: #10b981;
      --warning: #f59e0b;
      --text: #f8fafc;
      --text-muted: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Plus Jakarta Sans', -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      overflow-x: hidden;
      min-height: 100vh;
      position: relative;
    }
    #bg-canvas {
      position: fixed;
      top: 0;
      left: 0;
      width: 100vw;
      height: 100vh;
      z-index: 0;
      pointer-events: none;
    }
    .app-container {
      position: relative;
      z-index: 10;
      max-width: 1150px;
      margin: 0 auto;
      padding: 40px 24px;
    }
    .glass-card {
      background: var(--card-bg);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid var(--card-border);
      border-radius: 20px;
      padding: 32px;
      box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.8), 0 0 25px rgba(56, 189, 248, 0.12);
      transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.25s, border-color 0.25s;
      transform-style: preserve-3d;
      margin-bottom: 24px;
    }
    .glass-card:hover {
      border-color: var(--card-border-glow);
      box-shadow: 0 30px 60px -12px rgba(0, 0, 0, 0.9), 0 0 35px var(--primary-glow);
    }
    .badge-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 6px 14px;
      border-radius: 9999px;
      font-size: 12px;
      font-weight: 600;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      background: rgba(239, 68, 68, 0.12);
      border: 1px solid rgba(239, 68, 68, 0.35);
      color: var(--danger);
      margin-bottom: 16px;
    }
    .pulse-dot-red {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--danger);
      box-shadow: 0 0 10px var(--danger);
      animation: pulse 1.5s infinite;
    }
    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.4; transform: scale(0.85); }
    }
    h1 {
      font-size: 32px;
      font-weight: 800;
      letter-spacing: -0.02em;
      background: linear-gradient(135deg, #ffffff 0%, #cbd5e1 50%, #38bdf8 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      margin-bottom: 8px;
    }
    .subtitle {
      color: var(--text-muted);
      font-size: 15px;
      line-height: 1.6;
      margin-bottom: 24px;
    }
    .version-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 20px;
      margin-bottom: 24px;
    }
    .ver-card {
      background: rgba(3, 7, 18, 0.65);
      border-radius: 16px;
      padding: 24px;
      border: 1px solid rgba(148, 163, 184, 0.2);
    }
    .ver-card.baseline { border-color: rgba(16, 185, 129, 0.4); }
    .ver-card.candidate { border-color: rgba(239, 68, 68, 0.45); }
    .ver-title { font-size: 18px; font-weight: 700; margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center; }
    .progress-wrap { margin-bottom: 14px; }
    .progress-bar-bg { height: 8px; background: rgba(30, 41, 59, 0.8); border-radius: 999px; overflow: hidden; margin-top: 6px; }
    .progress-fill { height: 100%; border-radius: 999px; transition: width 0.4s; }
    .fill-green { background: linear-gradient(90deg, #10b981, #34d399); }
    .fill-blue { background: linear-gradient(90deg, #0284c7, #38bdf8); }
    .fill-red { background: linear-gradient(90deg, #dc2626, #ef4444); }
    .fill-amber { background: linear-gradient(90deg, #d97706, #f59e0b); }
    .trace-card {
      background: rgba(3, 7, 18, 0.88);
      border: 1px solid rgba(239, 68, 68, 0.3);
      border-radius: 14px;
      padding: 20px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 13px;
      line-height: 1.6;
      color: #e2e8f0;
      white-space: pre-wrap;
      word-break: break-word;
      max-height: 280px;
      overflow-y: auto;
      margin-bottom: 20px;
    }
    .footer-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-top: 16px;
      border-top: 1px solid rgba(148, 163, 184, 0.15);
      font-size: 13px;
      color: var(--text-muted);
    }
    .footer-bar a { color: var(--primary); text-decoration: none; font-weight: 600; }
    .footer-bar a:hover { text-decoration: underline; }
  </style>
</head>
<body>
  <canvas id="bg-canvas"></canvas>

  <div class="app-container">
    <div class="glass-card">
      <div class="badge-pill">
        <span class="pulse-dot-red"></span>
        CI REGRESSION GATE ACTIVE · PROMPT-V2 REGRESSION CAUGHT
      </div>
      <h1>LLM Evaluation &amp; Monitoring Dashboard</h1>
      <p class="subtitle">
        Automated CI quality gate catching accuracy degradation, p95 latency anomalies, and token cost spikes before production release.
      </p>

      <div class="presets-bar" style="display:flex; flex-wrap:wrap; gap:10px; margin-bottom:20px;">
        <button class="preset-btn" style="background:linear-gradient(135deg,#38bdf8,#0284c7); color:#030712; font-weight:700; border:none; padding:10px 18px; border-radius:12px; cursor:pointer;" onclick="runRegressionCheck()">⚡ Run CI Regression Gate</button>
        <button class="preset-btn" style="background:rgba(245,158,11,0.15); border:1px solid rgba(245,158,11,0.4); color:#fbbf24; padding:10px 18px; border-radius:12px; cursor:pointer;" onclick="simulateAnomaly()">📈 Test Latency P95 Anomaly</button>
        <button class="preset-btn" style="background:rgba(16,185,129,0.15); border:1px solid rgba(16,185,129,0.4); color:#34d399; padding:10px 18px; border-radius:12px; cursor:pointer;" onclick="fetchModelBreakdown()">📊 Multi-Model Benchmark</button>
        <button class="preset-btn" style="background:rgba(56,189,248,0.15); border:1px solid rgba(56,189,248,0.4); color:#38bdf8; padding:10px 18px; border-radius:12px; cursor:pointer;" onclick="simulateTraffic()">🧪 Ingest Telemetry Stream</button>
      </div>

      <div id="live-out" class="trace-card" style="display:none; margin-bottom:24px; max-height:260px; overflow-y:auto; border-color:rgba(56,189,248,0.4);"></div>

      <div class="version-grid">
        <div class="ver-card baseline">
          <div class="ver-title">
            <span style="color: #10b981;">🟢 Baseline: __BASE_VER__</span>
            <span style="font-size: 12px; color: #10b981; font-family: 'JetBrains Mono';">APPROVED PROD</span>
          </div>
          <div style="font-size: 13px; color: var(--text-muted); margin-bottom: 16px;">
            p95: <strong>__BASE_P95__ ms</strong> · Total Cost: <strong>$__BASE_COST__</strong>
          </div>
          <div class="progress-wrap">
            <div style="display:flex; justify-content:space-between; font-size:12px;">
              <span style="color:var(--text-muted);">Average Quality Score</span>
              <span style="font-weight:700; color:#10b981;">__BASE_QUAL__%</span>
            </div>
            <div class="progress-bar-bg"><div class="progress-fill fill-green" style="width:__BASE_QUAL__%;"></div></div>
          </div>
          <div class="progress-wrap">
            <div style="display:flex; justify-content:space-between; font-size:12px;">
              <span style="color:var(--text-muted);">Pass Rate (Exact Match)</span>
              <span style="font-weight:700; color:#38bdf8;">__BASE_PASS__%</span>
            </div>
            <div class="progress-bar-bg"><div class="progress-fill fill-blue" style="width:__BASE_PASS__%;"></div></div>
          </div>
        </div>

        <div class="ver-card candidate">
          <div class="ver-title">
            <span style="color: #ef4444;">🚨 Candidate: __CAND_VER__</span>
            <span style="font-size: 12px; color: #ef4444; font-family: 'JetBrains Mono';">CI GATE BLOCKED</span>
          </div>
          <div style="font-size: 13px; color: var(--text-muted); margin-bottom: 16px;">
            p95: <strong>__CAND_P95__ ms</strong> · Total Cost: <strong>$__CAND_COST__</strong>
          </div>
          <div class="progress-wrap">
            <div style="display:flex; justify-content:space-between; font-size:12px;">
              <span style="color:var(--text-muted);">Average Quality Score</span>
              <span style="font-weight:700; color:#ef4444;">__CAND_QUAL__%</span>
            </div>
            <div class="progress-bar-bg"><div class="progress-fill fill-red" style="width:__CAND_QUAL__%;"></div></div>
          </div>
          <div class="progress-wrap">
            <div style="display:flex; justify-content:space-between; font-size:12px;">
              <span style="color:var(--text-muted);">Pass Rate (Exact Match)</span>
              <span style="font-weight:700; color:#f59e0b;">__CAND_PASS__%</span>
            </div>
            <div class="progress-bar-bg"><div class="progress-fill fill-amber" style="width:__CAND_PASS__%;"></div></div>
          </div>
        </div>
      </div>

      <h3 style="font-size: 16px; margin-bottom: 10px; color: #f87171;">🚨 Caught Regression Failure Reasons</h3>
      <div class="trace-card">__REASONS_JSON__</div>

      <h3 style="font-size: 16px; margin-bottom: 10px;">🔍 Quarantine Failure Traces (__FAIL_COUNT__ Samples)</h3>
      <div class="trace-card">__FAILURES_JSON__</div>

      <div class="footer-bar" style="margin-top: 24px;">
        <span>Portfolio Project by <strong>Kushagra Gupta</strong></span>
        <span>
          <a href="/docs" target="_blank">OpenAPI Swagger</a> · 
          <a href="https://github.com/kushagragupta-23/llm-eval-monitoring-dashboard" target="_blank">GitHub</a>
        </span>
      </div>
    </div>
  </div>

  <script>
    // --- Interactive Logic (Registered Immediately) ---
    window.runRegressionCheck = async function() {
      const out = document.getElementById('live-out');
      if (!out) return;
      out.style.display = 'block';
      out.textContent = '⏳ Executing automated CI regression gate evaluation...';
      try {
        const r = await fetch('/regression/check');
        const data = await r.json();
        out.textContent = '⚡ CI REGRESSION GATE RESULT:\\n\\n' + JSON.stringify(data, null, 2);
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    window.simulateAnomaly = async function() {
      const out = document.getElementById('live-out');
      if (!out) return;
      out.style.display = 'block';
      out.textContent = '⏳ Querying p95 latency anomalies across deployed prompt versions...';
      try {
        const r = await fetch('/models');
        const data = await r.json();
        out.textContent = '📈 MODEL LATENCY & COST TELEMETRY:\\n\\n' + JSON.stringify(data, null, 2);
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    window.fetchModelBreakdown = async function() {
      const out = document.getElementById('live-out');
      if (!out) return;
      out.style.display = 'block';
      out.textContent = '⏳ Fetching model comparison breakdown...';
      try {
        const r = await fetch('/models');
        const data = await r.json();
        out.textContent = '📊 MULTI-MODEL PERFORMANCE BENCHMARK:\\n\\n' + JSON.stringify(data, null, 2);
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    window.simulateTraffic = async function() {
      const out = document.getElementById('live-out');
      if (!out) return;
      out.style.display = 'block';
      out.textContent = '⏳ Ingesting live telemetry stream into SQLite monitor store...';
      try {
        const r = await fetch('/simulate/traffic', {method: 'POST'});
        const data = await r.json();
        out.textContent = '🧪 INGESTION TELEMETRY & UPDATED REGRESSION STATUS:\\n\\n' + JSON.stringify(data, null, 2);
      } catch (err) {
        out.textContent = '❌ Error: ' + err.message;
      }
    };

    // --- 3D Three.js Interactive Telemetry Globe (Safe Fallback) ---
    (function init3D() {
      try {
        if (typeof THREE === 'undefined') return;
        const canvas = document.getElementById('bg-canvas');
        if (!canvas) return;
        const renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: true });
        renderer.setSize(window.innerWidth, window.innerHeight);
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 1000);
        camera.position.z = 28;

        const globeGeo = new THREE.SphereGeometry(12, 28, 28);
        const globeMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, wireframe: true, transparent: true, opacity: 0.25 });
        const globe = new THREE.Mesh(globeGeo, globeMat);
        scene.add(globe);

        const alertRing = new THREE.Mesh(
          new THREE.TorusGeometry(15, 0.12, 16, 90),
          new THREE.MeshBasicMaterial({ color: 0xef4444, wireframe: true, transparent: true, opacity: 0.4 })
        );
        alertRing.rotation.x = Math.PI / 3;
        scene.add(alertRing);

        let mouseX = 0, mouseY = 0;
        window.addEventListener('mousemove', function(e) {
          mouseX = (e.clientX - window.innerWidth / 2) * 0.0006;
          mouseY = (e.clientY - window.innerHeight / 2) * 0.0006;
        });

        window.addEventListener('resize', function() {
          camera.aspect = window.innerWidth / window.innerHeight;
          camera.updateProjectionMatrix();
          renderer.setSize(window.innerWidth, window.innerHeight);
        });

        function animate() {
          requestAnimationFrame(animate);
          globe.rotation.y += 0.0018 + mouseX * 0.04;
          globe.rotation.x += 0.001 + mouseY * 0.04;
          alertRing.rotation.z -= 0.002;
          renderer.render(scene, camera);
        }
        animate();
      } catch (e) {
        console.warn('3D telemetry canvas fallback active:', e);
      }
    })();
  </script>
</body>
</html>"""
        rendered = (
            raw_html
            .replace("__BASE_VER__", str(base["prompt_version"]))
            .replace("__BASE_P95__", str(base["p95_latency_ms"]))
            .replace("__BASE_COST__", f"{base['total_cost_usd']:.4f}")
            .replace("__BASE_QUAL__", str(b_qual_pct))
            .replace("__BASE_PASS__", str(b_pass_pct))
            .replace("__CAND_VER__", str(cand["prompt_version"]))
            .replace("__CAND_P95__", str(cand["p95_latency_ms"]))
            .replace("__CAND_COST__", f"{cand['total_cost_usd']:.4f}")
            .replace("__CAND_QUAL__", str(c_qual_pct))
            .replace("__CAND_PASS__", str(c_pass_pct))
            .replace("__REASONS_JSON__", json.dumps(report["reasons"], indent=2))
            .replace("__FAIL_COUNT__", str(len(failures)))
            .replace("__FAILURES_JSON__", json.dumps(failures[:4], indent=2))
        )
        return HTMLResponse(rendered)

    return app


if __name__ == "__main__":
    import sys

    store = EvalMonitorStore()
    report = seed_demo_regression(store)
    print(json.dumps(report, indent=2))
    if "--gate" in sys.argv and report["regression_detected"]:
        sys.exit(1)
