"""
TR-KIMS AI Agent — TAT Calculator
Computes turnaround time metrics by branch, department, test, doctor.
Zero external dependencies beyond pandas + numpy.
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Any

from agent.core.config import Config
from agent.core.logger import get_logger

log = get_logger("agent.analysis.tat_calculator")


@dataclass
class TATMetrics:
    """Full TAT analysis results for one reporting period."""
    total_samples: int = 0
    mean_tat: float = 0.0
    median_tat: float = 0.0
    p75_tat: float = 0.0
    p95_tat: float = 0.0
    min_tat: float = 0.0
    max_tat: float = 0.0
    within_sla: int = 0
    breach_count: int = 0
    sla_compliance_pct: float = 0.0

    by_branch: Dict[str, Any] = field(default_factory=dict)
    by_department: Dict[str, Any] = field(default_factory=dict)
    by_test: Dict[str, Any] = field(default_factory=dict)
    by_doctor: Dict[str, Any] = field(default_factory=dict)
    by_date: Dict[str, Any] = field(default_factory=dict)
    top_breaches: List[Dict] = field(default_factory=list)
    trend_data: Dict[str, Any] = field(default_factory=dict)


def calculate(df: pd.DataFrame) -> TATMetrics:
    """
    Main entry point — compute full TAT metrics from the validated DataFrame.
    Returns a TATMetrics object with all aggregations.
    """
    log.info("⏱️  Calculating TAT metrics...")

    # Compute TAT in minutes for each sample
    df = df.copy()
    df["tat_minutes"] = (
        df[Config.COL_REPORTED_AT] - df[Config.COL_ORDERED_AT]
    ).dt.total_seconds() / 60

    # Drop any remaining negative/zero TAT
    df = df[df["tat_minutes"] > 0]

    # Determine SLA limit per sample (use priority if available)
    df["sla_limit"] = df.get(Config.COL_PRIORITY, pd.Series("routine", index=df.index)).apply(
        _get_sla_limit
    )
    df["within_sla"] = df["tat_minutes"] <= df["sla_limit"]

    m = TATMetrics()
    m.total_samples = len(df)
    m.mean_tat = round(df["tat_minutes"].mean(), 2)
    m.median_tat = round(df["tat_minutes"].median(), 2)
    m.p75_tat = round(df["tat_minutes"].quantile(0.75), 2)
    m.p95_tat = round(df["tat_minutes"].quantile(0.95), 2)
    m.min_tat = round(df["tat_minutes"].min(), 2)
    m.max_tat = round(df["tat_minutes"].max(), 2)
    m.within_sla = int(df["within_sla"].sum())
    m.breach_count = m.total_samples - m.within_sla
    m.sla_compliance_pct = round((m.within_sla / m.total_samples) * 100, 1) if m.total_samples else 0

    log.info(
        f"  Overall → Mean: {m.mean_tat:.1f} min | "
        f"Compliance: {m.sla_compliance_pct}% | "
        f"Breaches: {m.breach_count}"
    )

    # Group-level aggregations
    m.by_branch = _group_metrics(df, Config.COL_BRANCH)
    m.by_department = _group_metrics(df, Config.COL_DEPARTMENT)
    m.by_test = _group_metrics(df, Config.COL_TEST_NAME)
    m.by_doctor = _group_metrics(df, Config.COL_DOCTOR)

    # Daily trend
    df["date"] = df[Config.COL_ORDERED_AT].dt.date
    m.by_date = _group_metrics(df, "date")

    # Top 10 SLA breaches (slowest samples)
    breach_df = df[~df["within_sla"]].nlargest(10, "tat_minutes")
    m.top_breaches = breach_df[[
        Config.COL_SAMPLE_ID, Config.COL_TEST_NAME,
        Config.COL_BRANCH, "tat_minutes", "sla_limit"
    ]].to_dict("records")

    # 7-day rolling trend
    daily = df.groupby("date")["tat_minutes"].mean().reset_index()
    daily.columns = ["date", "mean_tat"]
    daily["date"] = daily["date"].astype(str)
    m.trend_data = daily.to_dict("records")

    return m


def _get_sla_limit(priority: str) -> int:
    """Return SLA limit in minutes based on priority."""
    p = str(priority).lower().strip()
    if p in ("stat", "emergency", "critical"):
        return Config.TAT_SLA_STAT
    if p in ("urgent", "semi-urgent"):
        return Config.TAT_SLA_URGENT
    return Config.TAT_SLA_ROUTINE


def _group_metrics(df: pd.DataFrame, group_col: str) -> Dict[str, Any]:
    """Aggregate TAT metrics grouped by a single column."""
    result = {}
    for group_val, gdf in df.groupby(group_col):
        count = len(gdf)
        within = int(gdf["within_sla"].sum())
        result[str(group_val)] = {
            "count": count,
            "mean_tat": round(gdf["tat_minutes"].mean(), 2),
            "median_tat": round(gdf["tat_minutes"].median(), 2),
            "p95_tat": round(gdf["tat_minutes"].quantile(0.95), 2),
            "within_sla": within,
            "breach_count": count - within,
            "compliance_pct": round((within / count) * 100, 1) if count else 0,
        }
    return result


def metrics_to_dict(m: TATMetrics) -> dict:
    """Serialize TATMetrics to a plain dict for JSON output."""
    return {
        "total_samples": m.total_samples,
        "mean_tat": m.mean_tat,
        "median_tat": m.median_tat,
        "p75_tat": m.p75_tat,
        "p95_tat": m.p95_tat,
        "min_tat": m.min_tat,
        "max_tat": m.max_tat,
        "within_sla": m.within_sla,
        "breach_count": m.breach_count,
        "sla_compliance_pct": m.sla_compliance_pct,
        "by_branch": m.by_branch,
        "by_department": m.by_department,
        "by_test": m.by_test,
        "by_doctor": m.by_doctor,
        "by_date": m.by_date,
        "top_breaches": m.top_breaches,
        "trend_data": m.trend_data,
    }
