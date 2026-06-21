"""
TR-KIMS AI Agent — Professional PDF Report Generator
Uses reportlab (free, open-source) to produce branded PDF reports.
No paid PDF service required.
"""

import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any

from agent.core.config import Config
from agent.core.logger import get_logger
from agent.analysis.tat_calculator import TATMetrics
from agent.analysis.anomaly_detector import Anomaly

log = get_logger("agent.report.pdf_generator")

# Colors
COLOR_PRIMARY = (0.11, 0.37, 0.60)     # Deep blue
COLOR_ACCENT = (0.0, 0.72, 0.60)        # Teal
COLOR_DANGER = (0.86, 0.20, 0.20)       # Red
COLOR_SUCCESS = (0.18, 0.68, 0.40)      # Green
COLOR_WARN = (0.93, 0.58, 0.10)         # Amber
COLOR_LIGHT = (0.95, 0.97, 1.0)         # Light blue-white
COLOR_WHITE = (1.0, 1.0, 1.0)
COLOR_DARK = (0.10, 0.12, 0.18)


def generate_pdf(
    metrics: TATMetrics,
    insights: dict,
    anomalies: List[Anomaly],
    output_path: str,
) -> str:
    """
    Generate a full professional PDF TAT report.
    Returns the path to the generated PDF file.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm, mm
        from reportlab.lib import colors
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
            HRFlowable, PageBreak
        )
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    except ImportError:
        raise ImportError("Install reportlab: pip install reportlab")

    output_path = str(output_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )

    rl_primary = colors.Color(*COLOR_PRIMARY)
    rl_accent = colors.Color(*COLOR_ACCENT)
    rl_danger = colors.Color(*COLOR_DANGER)
    rl_success = colors.Color(*COLOR_SUCCESS)
    rl_warn = colors.Color(*COLOR_WARN)
    rl_light = colors.Color(*COLOR_LIGHT)

    styles = getSampleStyleSheet()
    style_h1 = ParagraphStyle("H1", fontSize=22, textColor=rl_primary,
                               spaceAfter=6, fontName="Helvetica-Bold", alignment=TA_CENTER)
    style_h2 = ParagraphStyle("H2", fontSize=14, textColor=rl_primary,
                               spaceBefore=14, spaceAfter=6, fontName="Helvetica-Bold")
    style_h3 = ParagraphStyle("H3", fontSize=11, textColor=rl_accent,
                               spaceBefore=8, spaceAfter=4, fontName="Helvetica-Bold")
    style_body = ParagraphStyle("Body", fontSize=9, spaceAfter=4, fontName="Helvetica",
                                leading=14)
    style_center = ParagraphStyle("Center", fontSize=9, alignment=TA_CENTER,
                                  fontName="Helvetica")
    style_sub = ParagraphStyle("Sub", fontSize=8, textColor=colors.grey,
                                fontName="Helvetica", alignment=TA_CENTER)

    story = []
    now = datetime.now()

    # ── HEADER ──────────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph(Config.HOSPITAL_NAME, style_h1))
    story.append(Paragraph(Config.REPORT_TITLE, ParagraphStyle(
        "Sub1", fontSize=14, textColor=rl_accent, alignment=TA_CENTER,
        fontName="Helvetica", spaceAfter=2
    )))
    story.append(Paragraph(
        f"Generated: {now.strftime('%d %B %Y, %I:%M %p')} | Environment: {Config.ENV}",
        style_sub
    ))
    story.append(HRFlowable(width="100%", thickness=2, color=rl_primary, spaceAfter=10))

    # ── KPI SUMMARY TABLE ────────────────────────────────────────────────────
    story.append(Paragraph("📊 Executive KPI Summary", style_h2))
    compliance_color = (
        rl_success if metrics.sla_compliance_pct >= 90 else
        rl_warn if metrics.sla_compliance_pct >= 75 else
        rl_danger
    )
    kpi_data = [
        ["Metric", "Value", "Status"],
        ["Total Samples", f"{metrics.total_samples:,}", ""],
        ["Overall Mean TAT", f"{metrics.mean_tat:.1f} min", ""],
        ["Median TAT", f"{metrics.median_tat:.1f} min", ""],
        ["95th Percentile TAT", f"{metrics.p95_tat:.1f} min", ""],
        ["SLA Compliance", f"{metrics.sla_compliance_pct}%",
         "✅ GOOD" if metrics.sla_compliance_pct >= 90 else
         "⚠️ MODERATE" if metrics.sla_compliance_pct >= 75 else "❌ CRITICAL"],
        ["SLA Breaches", f"{metrics.breach_count:,}",
         "✅ None" if metrics.breach_count == 0 else f"❌ {metrics.breach_count} breaches"],
        ["Anomalies Detected", f"{len(anomalies)}", ""],
    ]
    kpi_table = Table(kpi_data, colWidths=[7*cm, 5*cm, 5*cm])
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), rl_primary),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 1), (-1, -1), rl_light),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, rl_light]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWHEIGHT", (0, 0), (-1, -1), 18),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 0.4*cm))

    # ── AI EXECUTIVE SUMMARY ─────────────────────────────────────────────────
    story.append(Paragraph("🧠 AI Executive Summary", style_h2))
    story.append(Paragraph(
        insights.get("executive_summary", "No AI insights available."),
        style_body
    ))

    # Key Findings
    story.append(Paragraph("Key Findings", style_h3))
    for finding in insights.get("key_findings", []):
        story.append(Paragraph(f"• {finding}", style_body))

    # ── BRANCH-WISE ANALYSIS ─────────────────────────────────────────────────
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph("🏥 Branch-wise TAT Performance", style_h2))
    if metrics.by_branch:
        branch_data = [["Branch", "Count", "Mean TAT", "Median TAT", "Compliance %", "Breaches"]]
        for branch, bm in sorted(metrics.by_branch.items(),
                                  key=lambda x: x[1]["compliance_pct"]):
            branch_data.append([
                branch,
                str(bm["count"]),
                f"{bm['mean_tat']:.1f} min",
                f"{bm['median_tat']:.1f} min",
                f"{bm['compliance_pct']}%",
                str(bm["breach_count"]),
            ])
        branch_table = Table(branch_data, colWidths=[4.5*cm, 2*cm, 2.5*cm, 2.5*cm, 2.5*cm, 2.5*cm])
        branch_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), rl_accent),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, rl_light]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWHEIGHT", (0, 0), (-1, -1), 16),
        ]))
        story.append(branch_table)
    else:
        story.append(Paragraph("No branch data available.", style_body))

    # ── RECOMMENDATIONS ──────────────────────────────────────────────────────
    story.append(PageBreak())
    story.append(Paragraph("💡 AI Recommendations", style_h2))
    for rec in insights.get("recommendations", []):
        priority = rec.get("priority", "medium").upper()
        p_color = "red" if priority == "HIGH" else "orange" if priority == "MEDIUM" else "green"
        story.append(Paragraph(
            f'<font color="{p_color}"><b>[{priority}]</b></font> {rec.get("action", "")}',
            style_body
        ))
        story.append(Paragraph(
            f'&nbsp;&nbsp;&nbsp;→ Expected: {rec.get("expected_impact", "")}',
            ParagraphStyle("Impact", fontSize=8, textColor=colors.grey,
                           fontName="Helvetica", spaceAfter=6, leftIndent=12)
        ))

    # ── TOP ANOMALIES ────────────────────────────────────────────────────────
    if anomalies:
        story.append(Paragraph("🔴 Top TAT Anomalies", style_h2))
        top_anomalies = sorted(anomalies, key=lambda a: a.tat_minutes, reverse=True)[:10]
        anom_data = [["Sample ID", "Test", "Branch", "TAT (min)", "Z-Score", "Severity"]]
        for a in top_anomalies:
            anom_data.append([
                a.sample_id[:15], a.test_name[:20], a.branch,
                f"{a.tat_minutes:.1f}", f"{a.z_score:.2f}", a.severity.upper()
            ])
        anom_table = Table(anom_data, colWidths=[3*cm, 4*cm, 3*cm, 2.5*cm, 2*cm, 2.5*cm])
        anom_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), rl_danger),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(1, 0.95, 0.95)]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("ALIGN", (3, 0), (-1, -1), "CENTER"),
            ("ROWHEIGHT", (0, 0), (-1, -1), 16),
        ]))
        story.append(anom_table)

    # ── FOOTER ───────────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.5*cm))
    story.append(HRFlowable(width="100%", thickness=1, color=rl_primary))
    story.append(Paragraph(
        f"Prediction: {insights.get('prediction', '')}",
        ParagraphStyle("Pred", fontSize=8, textColor=colors.grey,
                       fontName="Helvetica-Oblique", spaceAfter=4)
    ))
    story.append(Paragraph(
        f"Generated by TR-KIMS AI Agent | {Config.ENV} | {now.strftime('%Y-%m-%d %H:%M')}",
        style_sub
    ))

    doc.build(story)
    log.info(f"📄 PDF report saved: {output_path}")
    return output_path
