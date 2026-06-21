"""
TR-KIMS AI Agent — Interactive HTML Dashboard Generator
Generates a self-contained, offline-capable HTML file with Plotly charts.
No server required — can be hosted on GitHub Pages / Netlify for free.
"""

import json
from pathlib import Path
from datetime import datetime
from typing import List

from agent.core.config import Config
from agent.core.logger import get_logger
from agent.analysis.tat_calculator import TATMetrics, metrics_to_dict
from agent.analysis.anomaly_detector import Anomaly, to_records

log = get_logger("agent.report.html_dashboard")


def generate_html(
    metrics: TATMetrics,
    insights: dict,
    anomalies: List[Anomaly],
    output_path: str,
) -> str:
    """
    Generate a beautiful interactive HTML dashboard.
    Returns the path to the generated HTML file.
    """
    output_path = str(output_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    metrics_dict = metrics_to_dict(metrics)
    anomaly_records = to_records(anomalies)
    now = datetime.now()

    # Build chart data
    branch_labels = list(metrics.by_branch.keys())
    branch_mean_tat = [v["mean_tat"] for v in metrics.by_branch.values()]
    branch_compliance = [v["compliance_pct"] for v in metrics.by_branch.values()]
    branch_breaches = [v["breach_count"] for v in metrics.by_branch.values()]

    trend_dates = [t["date"] for t in metrics.trend_data]
    trend_tat = [t["mean_tat"] for t in metrics.trend_data]

    dept_labels = list(metrics.by_department.keys())
    dept_tat = [v["mean_tat"] for v in metrics.by_department.values()]

    # Compliance gauge value
    compliance = metrics.sla_compliance_pct
    compliance_color = (
        "#2ab566" if compliance >= 90 else
        "#f5a623" if compliance >= 75 else
        "#e63329"
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{Config.REPORT_TITLE} | {Config.HOSPITAL_NAME}</title>
  <meta name="description" content="DIS TAT Report dashboard for {Config.HOSPITAL_NAME} — AI-powered turnaround time analytics">
  <script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    :root {{
      --primary: #1a5f99;
      --accent: #00b89f;
      --danger: #e63329;
      --success: #2ab566;
      --warning: #f5a623;
      --bg: #0d1117;
      --surface: #161b22;
      --surface2: #21262d;
      --text: #e6edf3;
      --text-muted: #8b949e;
      --border: #30363d;
      --radius: 12px;
    }}
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{
      font-family: 'Inter', sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
    }}

    /* HEADER */
    .header {{
      background: linear-gradient(135deg, #0d1117 0%, #1a2332 50%, #0d1f35 100%);
      border-bottom: 1px solid var(--border);
      padding: 28px 40px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .header-left h1 {{
      font-size: 1.6rem;
      font-weight: 800;
      background: linear-gradient(90deg, var(--accent), var(--primary));
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }}
    .header-left p {{ color: var(--text-muted); font-size: 0.85rem; margin-top: 4px; }}
    .header-right {{ text-align: right; }}
    .badge {{
      display: inline-block;
      padding: 4px 12px;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 600;
      background: rgba(0,184,159,0.15);
      color: var(--accent);
      border: 1px solid rgba(0,184,159,0.3);
    }}
    .timestamp {{ color: var(--text-muted); font-size: 0.78rem; margin-top: 6px; }}

    /* MAIN */
    .main {{ padding: 32px 40px; max-width: 1600px; margin: 0 auto; }}

    /* KPI GRID */
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 16px;
      margin-bottom: 32px;
    }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px;
      position: relative;
      overflow: hidden;
      transition: transform 0.2s, box-shadow 0.2s;
    }}
    .kpi-card:hover {{
      transform: translateY(-3px);
      box-shadow: 0 8px 32px rgba(0,184,159,0.15);
    }}
    .kpi-card::before {{
      content: '';
      position: absolute;
      top: 0; left: 0; right: 0;
      height: 3px;
      background: var(--accent-bar, var(--accent));
    }}
    .kpi-label {{ font-size: 0.75rem; color: var(--text-muted); font-weight: 500; text-transform: uppercase; letter-spacing: 0.06em; }}
    .kpi-value {{ font-size: 2rem; font-weight: 800; margin: 8px 0 4px; }}
    .kpi-sub {{ font-size: 0.78rem; color: var(--text-muted); }}

    /* CHARTS GRID */
    .charts-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
      margin-bottom: 24px;
    }}
    .chart-full {{ grid-column: 1 / -1; }}
    .chart-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px;
    }}
    .chart-title {{
      font-size: 0.9rem;
      font-weight: 600;
      color: var(--text);
      margin-bottom: 16px;
      display: flex;
      align-items: center;
      gap: 8px;
    }}

    /* AI INSIGHTS */
    .insights-card {{
      background: linear-gradient(135deg, rgba(26,95,153,0.2), rgba(0,184,159,0.1));
      border: 1px solid rgba(0,184,159,0.3);
      border-radius: var(--radius);
      padding: 24px;
      margin-bottom: 24px;
    }}
    .insights-title {{ font-size: 1rem; font-weight: 700; color: var(--accent); margin-bottom: 12px; }}
    .insights-summary {{ font-size: 0.9rem; line-height: 1.7; color: var(--text); margin-bottom: 16px; }}
    .insights-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
    .insights-section h4 {{ font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-muted); margin-bottom: 8px; }}
    .finding-item {{
      font-size: 0.82rem; color: var(--text);
      padding: 6px 0;
      border-bottom: 1px solid var(--border);
      line-height: 1.5;
    }}
    .rec-item {{
      padding: 8px 12px;
      border-radius: 8px;
      margin-bottom: 8px;
      font-size: 0.82rem;
    }}
    .rec-high {{ background: rgba(230,51,41,0.1); border-left: 3px solid var(--danger); }}
    .rec-medium {{ background: rgba(245,166,35,0.1); border-left: 3px solid var(--warning); }}
    .rec-low {{ background: rgba(42,181,102,0.1); border-left: 3px solid var(--success); }}

    /* ANOMALY TABLE */
    .anomaly-section {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px;
      margin-bottom: 24px;
    }}
    .anomaly-table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; }}
    .anomaly-table th {{
      padding: 10px 12px;
      text-align: left;
      background: var(--surface2);
      color: var(--text-muted);
      font-weight: 600;
      font-size: 0.75rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}
    .anomaly-table td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); }}
    .anomaly-table tr:hover td {{ background: var(--surface2); }}
    .severity-critical {{ color: var(--danger); font-weight: 700; }}
    .severity-high {{ color: var(--warning); font-weight: 600; }}

    /* FOOTER */
    .footer {{
      text-align: center;
      padding: 24px 40px;
      border-top: 1px solid var(--border);
      color: var(--text-muted);
      font-size: 0.78rem;
    }}

    @media (max-width: 768px) {{
      .charts-grid {{ grid-template-columns: 1fr; }}
      .insights-grid {{ grid-template-columns: 1fr; }}
      .main {{ padding: 20px; }}
      .header {{ padding: 20px; flex-direction: column; gap: 12px; }}
    }}
  </style>
</head>
<body>

<!-- HEADER -->
<header class="header">
  <div class="header-left">
    <h1>{Config.HOSPITAL_NAME}</h1>
    <p>{Config.REPORT_TITLE} · AI-Powered Analytics</p>
  </div>
  <div class="header-right">
    <span class="badge">🤖 AI Agent v1.0</span>
    <p class="timestamp">Generated: {now.strftime('%d %B %Y, %I:%M %p')}</p>
  </div>
</header>

<main class="main">

  <!-- KPI CARDS -->
  <div class="kpi-grid">
    <div class="kpi-card" style="--accent-bar: var(--primary);">
      <div class="kpi-label">Total Samples</div>
      <div class="kpi-value" style="color: var(--text);">{metrics.total_samples:,}</div>
      <div class="kpi-sub">This reporting period</div>
    </div>
    <div class="kpi-card" style="--accent-bar: var(--accent);">
      <div class="kpi-label">Mean TAT</div>
      <div class="kpi-value" style="color: var(--accent);">{metrics.mean_tat:.0f}<span style="font-size:1rem;"> min</span></div>
      <div class="kpi-sub">Median: {metrics.median_tat:.0f} min</div>
    </div>
    <div class="kpi-card" style="--accent-bar: {compliance_color};">
      <div class="kpi-label">SLA Compliance</div>
      <div class="kpi-value" style="color: {compliance_color};">{compliance}%</div>
      <div class="kpi-sub">{metrics.within_sla:,} of {metrics.total_samples:,} within SLA</div>
    </div>
    <div class="kpi-card" style="--accent-bar: var(--danger);">
      <div class="kpi-label">SLA Breaches</div>
      <div class="kpi-value" style="color: var(--danger);">{metrics.breach_count:,}</div>
      <div class="kpi-sub">Require immediate attention</div>
    </div>
    <div class="kpi-card" style="--accent-bar: var(--warning);">
      <div class="kpi-label">95th Pct TAT</div>
      <div class="kpi-value" style="color: var(--warning);">{metrics.p95_tat:.0f}<span style="font-size:1rem;"> min</span></div>
      <div class="kpi-sub">5% of samples exceed this</div>
    </div>
    <div class="kpi-card" style="--accent-bar: var(--primary);">
      <div class="kpi-label">Anomalies</div>
      <div class="kpi-value" style="color: var(--primary);">{len(anomalies)}</div>
      <div class="kpi-sub">Statistical outliers detected</div>
    </div>
  </div>

  <!-- AI INSIGHTS -->
  <div class="insights-card">
    <div class="insights-title">🧠 Gemini AI Insights</div>
    <p class="insights-summary">{insights.get('executive_summary', 'No AI insights available.')}</p>
    <div class="insights-grid">
      <div class="insights-section">
        <h4>Key Findings</h4>
        {"".join(f'<div class="finding-item">• {f}</div>' for f in insights.get("key_findings", []))}
      </div>
      <div class="insights-section">
        <h4>Recommendations</h4>
        {"".join('<div class="rec-item rec-' + r.get("priority", "medium") + '"><strong>[' + r.get("priority", "MEDIUM").upper() + ']</strong> ' + r.get("action", "") + '</div>' for r in insights.get("recommendations", []))}
      </div>
    </div>
    <p style="margin-top:16px; font-size:0.82rem; color:var(--text-muted); font-style:italic;">
      📈 Prediction: {insights.get('prediction', '')}
    </p>
  </div>

  <!-- CHARTS -->
  <div class="charts-grid">

    <!-- Branch TAT Bar Chart -->
    <div class="chart-card">
      <div class="chart-title">🏥 Branch-wise Mean TAT</div>
      <div id="chart-branch-tat"></div>
    </div>

    <!-- SLA Compliance Bar -->
    <div class="chart-card">
      <div class="chart-title">✅ SLA Compliance by Branch</div>
      <div id="chart-branch-compliance"></div>
    </div>

    <!-- Trend Line -->
    <div class="chart-card chart-full">
      <div class="chart-title">📈 Daily TAT Trend</div>
      <div id="chart-trend"></div>
    </div>

    <!-- Department Pie -->
    <div class="chart-card">
      <div class="chart-title">🔬 TAT by Department</div>
      <div id="chart-dept"></div>
    </div>

    <!-- Breach Gauge -->
    <div class="chart-card">
      <div class="chart-title">🎯 SLA Compliance Gauge</div>
      <div id="chart-gauge"></div>
    </div>

  </div>

  <!-- ANOMALY TABLE -->
  {'<div class="anomaly-section"><div class="chart-title">🔴 TAT Anomalies Detected</div><table class="anomaly-table"><thead><tr><th>Sample ID</th><th>Test Name</th><th>Branch</th><th>Dept</th><th>TAT (min)</th><th>Z-Score</th><th>Severity</th></tr></thead><tbody>' + "".join(f'<tr><td>{a["sample_id"]}</td><td>{a["test_name"]}</td><td>{a["branch"]}</td><td>{a["department"]}</td><td><strong>{a["tat_minutes"]:.1f}</strong></td><td>{a["z_score"]:.2f}</td><td class="severity-{a["severity"]}">{a["severity"].upper()}</td></tr>' for a in sorted(anomaly_records, key=lambda x: x["tat_minutes"], reverse=True)[:20]) + '</tbody></table></div>' if anomaly_records else ''}

</main>

<footer class="footer">
  TR-KIMS AI Agent · {Config.ENV} environment · {now.strftime('%Y-%m-%d %H:%M')} ·
  <span style="color: var(--accent);">$0 infrastructure cost</span>
</footer>

<script>
const plotlyConfig = {{ responsive: true, displayModeBar: false }};
const darkLayout = {{
  paper_bgcolor: '#161b22',
  plot_bgcolor: '#161b22',
  font: {{ color: '#e6edf3', family: 'Inter' }},
  margin: {{ t: 20, b: 40, l: 50, r: 20 }},
  xaxis: {{ gridcolor: '#30363d', linecolor: '#30363d' }},
  yaxis: {{ gridcolor: '#30363d', linecolor: '#30363d' }},
}};

// Branch TAT
Plotly.newPlot('chart-branch-tat', [{{
  type: 'bar',
  x: {json.dumps(branch_labels)},
  y: {json.dumps(branch_mean_tat)},
  marker: {{ color: '#00b89f', opacity: 0.85 }},
  text: {json.dumps([f'{v:.1f}' for v in branch_mean_tat])},
  textposition: 'outside',
}}], {{...darkLayout, showlegend: false}}, plotlyConfig);

// SLA Compliance
Plotly.newPlot('chart-branch-compliance', [{{
  type: 'bar',
  x: {json.dumps(branch_labels)},
  y: {json.dumps(branch_compliance)},
  marker: {{ color: {json.dumps(['#2ab566' if v >= 90 else '#f5a623' if v >= 75 else '#e63329' for v in branch_compliance])} }},
  text: {json.dumps([f'{v}%' for v in branch_compliance])},
  textposition: 'outside',
}}], {{...darkLayout, yaxis: {{...darkLayout.yaxis, range: [0, 110]}}}}, plotlyConfig);

// Trend
Plotly.newPlot('chart-trend', [{{
  type: 'scatter',
  mode: 'lines+markers',
  x: {json.dumps(trend_dates)},
  y: {json.dumps(trend_tat)},
  line: {{ color: '#1a5f99', width: 2.5 }},
  marker: {{ color: '#00b89f', size: 6 }},
  fill: 'tozeroy',
  fillcolor: 'rgba(0,184,159,0.08)',
}}], {{...darkLayout}}, plotlyConfig);

// Dept
Plotly.newPlot('chart-dept', [{{
  type: 'pie',
  labels: {json.dumps(dept_labels)},
  values: {json.dumps(dept_tat)},
  hole: 0.45,
  marker: {{ colors: ['#1a5f99','#00b89f','#f5a623','#e63329','#7c5cbf','#2ab566','#e91e8c','#ff6b35'] }},
  textfont: {{ color: '#e6edf3' }},
}}], {{...darkLayout, margin: {{t:20,b:20,l:20,r:20}}}}, plotlyConfig);

// Gauge
Plotly.newPlot('chart-gauge', [{{
  type: 'indicator',
  mode: 'gauge+number+delta',
  value: {compliance},
  delta: {{ reference: 90, valueformat: '.1f' }},
  gauge: {{
    axis: {{ range: [0, 100], tickcolor: '#8b949e' }},
    bar: {{ color: '{compliance_color}' }},
    bgcolor: '#21262d',
    bordercolor: '#30363d',
    steps: [
      {{ range: [0, 75], color: 'rgba(230,51,41,0.15)' }},
      {{ range: [75, 90], color: 'rgba(245,166,35,0.15)' }},
      {{ range: [90, 100], color: 'rgba(42,181,102,0.15)' }},
    ],
    threshold: {{ line: {{ color: '#ffffff', width: 2 }}, thickness: 0.75, value: 90 }},
  }},
  number: {{ suffix: '%', font: {{ size: 48, color: '{compliance_color}' }} }},
}}], {{...darkLayout, margin: {{t:30,b:20,l:30,r:30}}}}, plotlyConfig);
</script>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    log.info(f"🌐 HTML dashboard saved: {output_path}")
    return output_path
