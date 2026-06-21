"""
TR-KIMS AI Agent — Anomaly Detector
Uses statistical methods (Z-score + IQR) — no paid ML service required.
Detects branches/departments with consistent TAT breaches.
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any
from dataclasses import dataclass

from agent.core.config import Config
from agent.core.logger import get_logger

log = get_logger("agent.analysis.anomaly_detector")

Z_SCORE_THRESHOLD = 2.5    # Flag if Z-score > 2.5
IQR_MULTIPLIER = 1.5       # Flag if beyond 1.5 × IQR fence


@dataclass
class Anomaly:
    sample_id: str
    test_name: str
    branch: str
    department: str
    tat_minutes: float
    z_score: float
    method: str        # "zscore" or "iqr"
    severity: str      # "high" | "critical"


def detect(df: pd.DataFrame) -> List[Anomaly]:
    """
    Detect TAT anomalies in the DataFrame.
    Returns a list of Anomaly objects for individual sample outliers.
    """
    df = df.copy()
    df["tat_minutes"] = (
        df[Config.COL_REPORTED_AT] - df[Config.COL_ORDERED_AT]
    ).dt.total_seconds() / 60
    df = df[df["tat_minutes"] > 0]

    anomalies: List[Anomaly] = []

    # Z-score method (overall)
    mean = df["tat_minutes"].mean()
    std = df["tat_minutes"].std()
    if std > 0:
        df["z_score"] = (df["tat_minutes"] - mean) / std
        zscore_mask = df["z_score"].abs() > Z_SCORE_THRESHOLD
        for _, row in df[zscore_mask].iterrows():
            anomalies.append(Anomaly(
                sample_id=str(row.get(Config.COL_SAMPLE_ID, "N/A")),
                test_name=str(row.get(Config.COL_TEST_NAME, "N/A")),
                branch=str(row.get(Config.COL_BRANCH, "Unknown")),
                department=str(row.get(Config.COL_DEPARTMENT, "Unknown")),
                tat_minutes=round(row["tat_minutes"], 2),
                z_score=round(row["z_score"], 2),
                method="zscore",
                severity="critical" if row["z_score"] > 3.5 else "high",
            ))

    # IQR method (per branch — catches localized anomalies)
    for branch, bdf in df.groupby(Config.COL_BRANCH):
        if len(bdf) < 5:
            continue
        q1 = bdf["tat_minutes"].quantile(0.25)
        q3 = bdf["tat_minutes"].quantile(0.75)
        iqr = q3 - q1
        upper_fence = q3 + IQR_MULTIPLIER * iqr
        outliers = bdf[bdf["tat_minutes"] > upper_fence]
        for _, row in outliers.iterrows():
            # Avoid duplicate with z-score detection
            already_flagged = any(
                a.sample_id == str(row.get(Config.COL_SAMPLE_ID)) for a in anomalies
            )
            if not already_flagged:
                z = row.get("z_score", 0)
                anomalies.append(Anomaly(
                    sample_id=str(row.get(Config.COL_SAMPLE_ID, "N/A")),
                    test_name=str(row.get(Config.COL_TEST_NAME, "N/A")),
                    branch=str(branch),
                    department=str(row.get(Config.COL_DEPARTMENT, "Unknown")),
                    tat_minutes=round(row["tat_minutes"], 2),
                    z_score=round(z, 2),
                    method="iqr",
                    severity="high",
                ))

    log.info(f"🔴 Detected {len(anomalies)} TAT anomalies")
    return anomalies


def branch_summary(anomalies: List[Anomaly]) -> Dict[str, Any]:
    """Summarize anomaly counts per branch for reporting."""
    summary: Dict[str, int] = {}
    for a in anomalies:
        summary[a.branch] = summary.get(a.branch, 0) + 1
    return dict(sorted(summary.items(), key=lambda x: x[1], reverse=True))


def to_records(anomalies: List[Anomaly]) -> List[Dict]:
    return [
        {
            "sample_id": a.sample_id,
            "test_name": a.test_name,
            "branch": a.branch,
            "department": a.department,
            "tat_minutes": a.tat_minutes,
            "z_score": a.z_score,
            "method": a.method,
            "severity": a.severity,
        }
        for a in anomalies
    ]
