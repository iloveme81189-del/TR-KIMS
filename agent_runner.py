#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════════╗
║         TR-KIMS AI AGENT — MAIN ENTRY POINT                             ║
║         EHR DIS TAT Report Automation · Zero Budget · Runs Anywhere     ║
╠══════════════════════════════════════════════════════════════════════════╣
║  Usage:                                                                  ║
║    python agent_runner.py              # Run once immediately            ║
║    python agent_runner.py --schedule   # Run on daily schedule           ║
║    python agent_runner.py --dry-run    # Validate config only            ║
║    python agent_runner.py --validate   # Validate data only              ║
╚══════════════════════════════════════════════════════════════════════════╝
"""

import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

# ── Bootstrap ─────────────────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent))

from agent.core.config import Config
from agent.core.logger import get_logger
from agent.core.memory import AgentMemory
from agent.core.scheduler import AgentScheduler

log = get_logger("agent_runner", log_dir=Config.LOGS_DIR)


def pipeline():
    """
    Full agent pipeline: Fetch → Validate → Analyze → Report → Alert
    Called once per run (either scheduled or manual).
    """
    run_start = datetime.now()
    log.info("=" * 60)
    log.info(f"🚀 TR-KIMS AI Agent starting | {run_start.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"   Environment : {Config.ENV}")
    log.info(f"   Hospital    : {Config.HOSPITAL_NAME}")
    log.info(f"   Data Source : {Config.DATA_SOURCE_TYPE}")
    log.info("=" * 60)

    Config.ensure_dirs()
    memory = AgentMemory(Config.MEMORY_DB_PATH)

    # ── STEP 1: Fetch Data ────────────────────────────────────────────────────
    log.info("STEP 1/5 ─ Fetching EHR data...")
    from agent.data.fetcher import fetch_data
    try:
        df = fetch_data()
    except FileNotFoundError as e:
        log.error(f"Data file not found: {e}")
        log.error("Place your EHR data file at: data/ehr_data.xlsx (or configure DATA_FILE_PATH)")
        memory.log_run("failed", notes=str(e))
        _create_sample_data()
        log.info("📝 Sample data file created at data/ehr_data.xlsx — populate with real data and re-run")
        return

    # ── STEP 2: Validate ──────────────────────────────────────────────────────
    log.info("STEP 2/5 ─ Validating data...")
    from agent.data.validator import validate
    df, validation_report = validate(df)
    if not validation_report.is_ok:
        log.error("Validation failed — aborting run")
        memory.log_run("failed", notes="Validation failed")
        return

    # ── STEP 3: Analyze ───────────────────────────────────────────────────────
    log.info("STEP 3/5 ─ Calculating TAT metrics & detecting anomalies...")
    from agent.analysis.tat_calculator import calculate
    from agent.analysis.anomaly_detector import detect as detect_anomalies, branch_summary
    from agent.analysis.ai_insights import generate_insights

    metrics = calculate(df)
    anomalies = detect_anomalies(df)

    # Update memory baselines
    for branch, bm in metrics.by_branch.items():
        memory.update_baseline(f"branch:{branch}", bm["mean_tat"], bm["median_tat"], bm["p95_tat"])
    for a in anomalies:
        memory.record_anomaly(f"{a.branch}:{a.department}", a.tat_minutes, a.z_score)

    log.info("STEP 3.5/5 ─ Generating AI insights...")
    insights = generate_insights(metrics, anomaly_count=len(anomalies))

    # ── STEP 4: Generate Reports ──────────────────────────────────────────────
    log.info("STEP 4/5 ─ Generating reports...")
    timestamp = run_start.strftime("%Y%m%d_%H%M%S")
    pdf_path = html_path = None

    if Config.GENERATE_PDF:
        from agent.report.pdf_generator import generate_pdf
        pdf_path = str(Config.OUTPUT_DIR / f"TAT_Report_{timestamp}.pdf")
        try:
            generate_pdf(metrics, insights, anomalies, pdf_path)
        except ImportError as e:
            log.warning(f"PDF skipped: {e}")
            pdf_path = None

    if Config.GENERATE_HTML:
        from agent.report.html_dashboard import generate_html
        html_path = str(Config.OUTPUT_DIR / f"TAT_Dashboard_{timestamp}.html")
        generate_html(metrics, insights, anomalies, html_path)

    # Export metrics JSON (for web UI integration)
    from agent.analysis.tat_calculator import metrics_to_dict
    from agent.analysis.anomaly_detector import to_records
    json_path = str(Config.OUTPUT_DIR / "latest_metrics.json")
    with open(json_path, "w") as f:
        json.dump({
            "generated_at": run_start.isoformat(),
            "hospital": Config.HOSPITAL_NAME,
            "metrics": metrics_to_dict(metrics),
            "insights": insights,
            "anomalies": to_records(anomalies),
            "validation": {
                "total": validation_report.total_records,
                "valid": validation_report.valid_records,
                "dropped": validation_report.dropped_records,
                "warnings": validation_report.warnings,
            }
        }, f, indent=2, default=str)
    log.info(f"📦 Metrics JSON: {json_path}")

    # ── STEP 5: Send Alerts ───────────────────────────────────────────────────
    log.info("STEP 5/5 ─ Sending alerts...")
    from agent.report.alert_sender import send_all_alerts
    alert_results = send_all_alerts(metrics, insights, pdf_path, html_path)

    # ── COMPLETE ──────────────────────────────────────────────────────────────
    duration = (datetime.now() - run_start).total_seconds()
    memory.log_run(
        status="success",
        records=metrics.total_samples,
        mean_tat=metrics.mean_tat,
        sla_breach=metrics.sla_compliance_pct,
        report_path=pdf_path or html_path,
    )

    log.info("=" * 60)
    log.info(f"✅ Agent run complete in {duration:.1f}s")
    log.info(f"   Samples    : {metrics.total_samples:,}")
    log.info(f"   Mean TAT   : {metrics.mean_tat:.1f} min")
    log.info(f"   Compliance : {metrics.sla_compliance_pct}%")
    log.info(f"   Anomalies  : {len(anomalies)}")
    if pdf_path:
        log.info(f"   PDF        : {pdf_path}")
    if html_path:
        log.info(f"   Dashboard  : {html_path}")
    log.info("=" * 60)


def _create_sample_data():
    """Create a sample Excel file so the agent can be tested immediately."""
    try:
        import pandas as pd
        from agent.core.config import Config
        import random
        from datetime import datetime, timedelta

        branches = ["Main Campus", "North Branch", "South Branch", "East Branch"]
        departments = ["Biochemistry", "Hematology", "Microbiology", "Serology"]
        tests = ["CBC", "LFT", "RFT", "Blood Culture", "HbA1c", "Lipid Profile", "TSH"]
        priorities = ["routine", "urgent", "stat"]

        rows = []
        base_time = datetime.now() - timedelta(days=7)
        for i in range(200):
            ordered = base_time + timedelta(
                days=random.randint(0, 6),
                hours=random.randint(7, 20),
                minutes=random.randint(0, 59)
            )
            tat_min = random.choice([
                random.randint(30, 90),   # Normal
                random.randint(90, 180),  # Moderate
                random.randint(180, 600), # Breach
            ])
            reported = ordered + timedelta(minutes=tat_min)
            rows.append({
                "sample_id": f"S{10000 + i:05d}",
                "test_name": random.choice(tests),
                "ordered_at": ordered.strftime("%Y-%m-%d %H:%M:%S"),
                "reported_at": reported.strftime("%Y-%m-%d %H:%M:%S"),
                "branch": random.choice(branches),
                "department": random.choice(departments),
                "priority": random.choice(priorities),
                "doctor": f"Dr. {random.choice(['Smith','Patel','Kumar','Jones','Ahmed'])}",
            })

        df = pd.DataFrame(rows)
        Config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        sample_path = str(Config.DATA_DIR / "ehr_data.xlsx")
        df.to_excel(sample_path, index=False)
        log.info(f"✅ Sample data created: {sample_path} ({len(rows)} records)")
    except ImportError:
        log.warning("pandas/openpyxl not installed — cannot create sample data")


def dry_run():
    """Validate configuration and print summary without running the pipeline."""
    Config.ensure_dirs()
    warnings = Config.validate()
    print("\n🔍 TR-KIMS AI Agent — Config Validation")
    print("=" * 50)
    summary = Config.summary()
    for k, v in summary.items():
        print(f"  {k:<22} : {v}")
    print("=" * 50)
    if warnings:
        for w in warnings:
            print(w)
    else:
        print("✅ All required config is set")
    print()


def main():
    Config.init_vault()
    parser = argparse.ArgumentParser(
        description="TR-KIMS AI Agent — EHR DIS TAT Report Automation"
    )
    parser.add_argument("--schedule", action="store_true",
                        help="Run on recurring daily schedule")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate config only, do not run pipeline")
    parser.add_argument("--validate", action="store_true",
                        help="Fetch and validate data only")
    parser.add_argument("--create-sample", action="store_true",
                        help="Create a sample EHR data file for testing")
    args = parser.parse_args()

    if args.dry_run:
        dry_run()
        return

    if args.create_sample:
        Config.ensure_dirs()
        _create_sample_data()
        return

    if args.validate:
        Config.ensure_dirs()
        from agent.data.fetcher import fetch_data
        from agent.data.validator import validate
        df = fetch_data()
        _, report = validate(df)
        print(report.summary())
        return

    if args.schedule:
        scheduler = AgentScheduler(
            run_time=Config.SCHEDULE_TIME_LOCAL,
            timezone_note="local time"
        )
        scheduler.start(pipeline, run_now=True)
    else:
        # Default: run once immediately
        pipeline()


if __name__ == "__main__":
    main()
