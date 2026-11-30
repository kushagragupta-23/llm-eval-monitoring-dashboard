from __future__ import annotations

import html
import json
from typing import Any

from portfolio_ui import render_page


def py_field(label: object, value: object) -> str:
    return f"<div class=\"kv\"><div class=\"k\">{html.escape(str(label))}</div><div class=\"v\">{html.escape(str(value))}</div></div>"


def py_progress(value: object, label: str = "") -> str:
    try:
        width = max(0, min(100, int(float(value))))
    except (TypeError, ValueError):
        width = 0
    return f"<div style=\"display:grid;gap:7px\"><div style=\"display:flex;justify-content:space-between;color:var(--muted);font-size:12px\"><span>{html.escape(label)}</span><strong>{width}%</strong></div><div class=\"progress\"><span style=\"--w:{width}%\"></span></div></div>"


def render_monitor_page(*, report: dict[str, Any], failures: list[dict[str, Any]]) -> str:
    base = report["baseline"]
    cand = report["candidate"]
    b_qual = round(float(base["avg_quality"]) * 100)
    c_qual = round(float(cand["avg_quality"]) * 100)
    b_pass = round(float(base["pass_rate"]) * 100)
    c_pass = round(float(cand["pass_rate"]) * 100)
    regression = bool(report.get("regression_detected"))
    reasons = json.dumps(report.get("reasons", []), indent=2)
    failure_json = json.dumps(failures[:4], indent=2)

    body = f"""
  <section class="metrics">
    <div class="metric {'bad' if regression else 'good'}"><div class="metric-label">CI gate</div><div class="metric-value">{'Blocked' if regression else 'Passing'}</div><div class="metric-note">Regression comparison is active</div></div>
    <div class="metric warn"><div class="metric-label">Candidate p95</div><div class="metric-value">{cand['p95_latency_ms']}ms</div><div class="metric-note">Baseline p95: {base['p95_latency_ms']}ms</div></div>
    <div class="metric accent"><div class="metric-label">Quality delta</div><div class="metric-value">{c_qual - b_qual}%</div><div class="metric-note">Candidate minus baseline</div></div>
    <div class="metric"><div class="metric-label">Failure traces</div><div class="metric-value">{len(failures)}</div><div class="metric-note">Quarantined eval examples</div></div>
  </section>

  <main class="workspace" style="grid-template-columns:minmax(0,1fr) minmax(360px,.52fr)">
    <section class="panel">
      <div class="panel-header"><h2 class="panel-title">Prompt version comparison</h2><span class="panel-tag">Quality · latency · cost</span></div>
      <div class="panel-body stack">
        <div class="grid-2">
          <article class="item-card" style="border-color:rgba(52,211,153,.35)"><div class="item-head"><span class="item-title">Baseline · {base['prompt_version']}</span><span class="score">production</span></div><div class="stack">{py_progress(b_qual, 'Average quality')}{py_progress(b_pass, 'Pass rate')}<div class="kv-grid">{py_field('p95 latency', str(base['p95_latency_ms']) + ' ms')}{py_field('Total cost', '$' + str(round(float(base['total_cost_usd']), 5)))}</div></div></article>
          <article class="item-card" style="border-color:rgba(251,113,133,.38)"><div class="item-head"><span class="item-title">Candidate · {cand['prompt_version']}</span><span class="score">candidate</span></div><div class="stack">{py_progress(c_qual, 'Average quality')}{py_progress(c_pass, 'Pass rate')}<div class="kv-grid">{py_field('p95 latency', str(cand['p95_latency_ms']) + ' ms')}{py_field('Total cost', '$' + str(round(float(cand['total_cost_usd']), 5)))}</div></div></article>
        </div>
        <div class="result-banner {'bad' if regression else 'good'}"><strong>{'Regression detected — deployment should be blocked' if regression else 'No regression detected'}</strong><span>Automatic quality, cost, and p95 latency gate.</span></div>
        <div><div class="field"><label>Regression reasons</label></div><pre>{reasons}</pre></div>
        <div><div class="field"><label>Representative failure traces</label></div><pre>{failure_json}</pre></div>
      </div>
    </section>

    <aside class="panel">
      <div class="panel-header"><h2 class="panel-title">Operations console</h2><span class="panel-tag">Live telemetry</span></div>
      <div class="panel-body stack">
        <div class="actions" style="display:grid"><button class="btn" id="gate-btn">Run regression gate</button><button class="btn secondary" id="traffic-btn">Ingest telemetry stream</button><button class="btn ghost" id="models-btn">Model breakdown</button></div>
        <div id="live-empty" class="empty-state" style="min-height:180px"><div><div class="empty-icon">↯</div><strong>No live operation yet</strong><p>Use the controls to query the monitoring API.</p></div></div>
        <div id="live-output" class="hidden"></div>
      </div>
    </aside>
  </main>
"""
    script = r"""
function showOutput(title, data) {
  $('live-empty').classList.add('hidden'); $('live-output').classList.remove('hidden');
  $('live-output').innerHTML = `<div class="item-card"><div class="item-head"><span class="item-title">${esc(title)}</span></div><pre>${esc(pretty(data))}</pre></div>`;
}
async function runGate() { const btn=$('gate-btn'); setBusy(btn,true,'Checking…'); try { showOutput('Regression gate result', await requestJSON('/regression/check')); } catch(e) { showOutput('Regression gate error', e.message); } finally { setBusy(btn,false,'Run regression gate'); } }
async function traffic() { const btn=$('traffic-btn'); setBusy(btn,true,'Ingesting…'); try { showOutput('Telemetry ingestion result', await requestJSON('/simulate/traffic',{method:'POST'})); } catch(e) { showOutput('Telemetry error', e.message); } finally { setBusy(btn,false,'Ingest telemetry stream'); } }
async function models() { const btn=$('models-btn'); setBusy(btn,true,'Loading…'); try { showOutput('Model performance breakdown', await requestJSON('/models')); } catch(e) { showOutput('Model breakdown error', e.message); } finally { setBusy(btn,false,'Model breakdown'); } }
$('gate-btn').addEventListener('click',runGate); $('traffic-btn').addEventListener('click',traffic); $('models-btn').addEventListener('click',models);
"""
    return render_page(
        title="LLM Evaluation & Monitoring Dashboard",
        eyebrow="LLMOps observability · Project 05",
        description="A production monitoring console for prompt and model releases that compares quality, pass rate, p95 latency, and cost while preserving failure evidence for CI regression decisions.",
        body=body,
        script=script,
        steps=[
            "Capture latency, cost, quality, and pass/fail telemetry.",
            "Compare candidate prompts against the production baseline.",
            "Block regressions with inspectable failure evidence.",
        ],
        accent="#38bdf8",
        accent_2="#fb7185",
        theme="monitor",
    )
