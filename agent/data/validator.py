"""
TR-KIMS AI Agent — Data Validator
Checks data quality before analysis. Flags and quarantines bad records.
"""

import pandas as pd
from dataclasses import dataclass, field
from typing import List

from agent.core.config import Config
from agent.core.logger import get_logger

log = get_logger("agent.data.validator")


@dataclass
class ValidationReport:
    total_records: int = 0
    valid_records: int = 0
    dropped_records: int = 0
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def is_ok(self) -> bool:
        return self.valid_records > 0 and len(self.errors) == 0

    def summary(self) -> str:
        lines = [
            f"📊 Validation Summary",
            f"   Total   : {self.total_records:,}",
            f"   Valid   : {self.valid_records:,}",
            f"   Dropped : {self.dropped_records:,}",
        ]
        for w in self.warnings:
            lines.append(f"   ⚠️  {w}")
        for e in self.errors:
            lines.append(f"   ❌ {e}")
        return "\n".join(lines)


def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, ValidationReport]:
    """
    Validate and clean the input DataFrame.

    Returns:
        (clean_df, report) — the cleaned DataFrame and a validation report.
    """
    report = ValidationReport(total_records=len(df))
    log.info(f"🔍 Validating {len(df):,} records...")

    # 1. Drop duplicates
    before = len(df)
    df = df.drop_duplicates(subset=[Config.COL_SAMPLE_ID, Config.COL_TEST_NAME], keep="last")
    dupes = before - len(df)
    if dupes:
        report.warnings.append(f"{dupes} duplicate sample+test combinations removed")
        log.warning(f"  Removed {dupes} duplicates")

    # 2. Drop rows with missing required timestamps
    mask_ordered = df[Config.COL_ORDERED_AT].isna()
    mask_reported = df[Config.COL_REPORTED_AT].isna()
    bad_time = mask_ordered | mask_reported
    if bad_time.sum():
        report.warnings.append(f"{bad_time.sum()} records dropped: missing timestamps")
        log.warning(f"  Dropped {bad_time.sum()} rows with missing timestamps")
        df = df[~bad_time]

    # 3. Drop rows where reported_at < ordered_at (data entry error)
    mask_reversed = df[Config.COL_REPORTED_AT] < df[Config.COL_ORDERED_AT]
    if mask_reversed.sum():
        report.warnings.append(f"{mask_reversed.sum()} records dropped: reported before ordered")
        log.warning(f"  Dropped {mask_reversed.sum()} rows with reversed timestamps")
        df = df[~mask_reversed]

    # 4. Drop rows with missing sample ID
    mask_no_id = df[Config.COL_SAMPLE_ID].isna() | (df[Config.COL_SAMPLE_ID].astype(str).str.strip() == "")
    if mask_no_id.sum():
        report.warnings.append(f"{mask_no_id.sum()} records dropped: missing sample ID")
        df = df[~mask_no_id]

    # 5. Flag extreme TAT outliers (>30 days — likely data error)
    tat_minutes = (df[Config.COL_REPORTED_AT] - df[Config.COL_ORDERED_AT]).dt.total_seconds() / 60
    extreme = tat_minutes > 43_200  # 30 days in minutes
    if extreme.sum():
        report.warnings.append(f"{extreme.sum()} records have TAT > 30 days (flagged, kept)")
        log.warning(f"  {extreme.sum()} records with TAT > 30 days (suspicious)")

    report.valid_records = len(df)
    report.dropped_records = report.total_records - report.valid_records

    if report.valid_records == 0:
        report.errors.append("No valid records remaining after validation!")
        log.error("❌ Validation failed — zero valid records")

    log.info(report.summary())
    return df.reset_index(drop=True), report
