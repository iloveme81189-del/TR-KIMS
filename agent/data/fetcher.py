"""
TR-KIMS AI Agent — Data Fetcher
Multi-source input adapter: Excel, CSV, Google Sheets, SQLite, MySQL.
All free-tier compatible — no paid data connectors.
"""

import pandas as pd
from pathlib import Path
from typing import Optional

from agent.core.config import Config
from agent.core.logger import get_logger

log = get_logger("agent.data.fetcher")

# Standard normalized column schema
REQUIRED_COLS = [
    Config.COL_SAMPLE_ID,
    Config.COL_TEST_NAME,
    Config.COL_ORDERED_AT,
    Config.COL_REPORTED_AT,
]

OPTIONAL_COLS = [
    Config.COL_BRANCH,
    Config.COL_DEPARTMENT,
    Config.COL_PRIORITY,
    Config.COL_DOCTOR,
]


def fetch_data() -> pd.DataFrame:
    """
    Main dispatcher — fetches data from the configured source.
    Returns a normalized DataFrame.
    """
    source = Config.DATA_SOURCE_TYPE.lower()
    log.info(f"📥 Fetching data from source: {source}")

    if source == "excel":
        df = _from_excel(Config.DATA_FILE_PATH)
    elif source == "csv":
        df = _from_csv(Config.DATA_FILE_PATH)
    elif source == "google_sheets":
        df = _from_google_sheets(Config.GOOGLE_SHEET_ID, Config.GOOGLE_SHEET_RANGE)
    elif source in ("sqlite", "db"):
        df = _from_sqlite(Config.DB_CONNECTION_STRING)
    elif source == "mysql":
        df = _from_mysql(Config.DB_CONNECTION_STRING)
    else:
        raise ValueError(f"Unknown DATA_SOURCE_TYPE: '{source}'")

    log.info(f"✅ Fetched {len(df):,} records")
    df = _normalize(df)
    return df


# ── Source Adapters ────────────────────────────────────────────────────────

def _from_excel(path: str) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Excel file not found: {path}")
    log.debug(f"Reading Excel: {path}")
    # Try each sheet; use the first one that has the required columns
    xl = pd.ExcelFile(path)
    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        if all(c in df.columns for c in REQUIRED_COLS):
            log.info(f"  Using sheet: '{sheet}' ({len(df)} rows)")
            return df
    # Fallback: just return the first sheet
    log.warning("Required columns not found in any sheet — returning Sheet 1 as-is")
    return xl.parse(xl.sheet_names[0])


def _from_csv(path: str) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    log.debug(f"Reading CSV: {path}")
    return pd.read_csv(path)


def _from_google_sheets(sheet_id: str, range_: str) -> pd.DataFrame:
    """Reads public or service-account-authenticated Google Sheet."""
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        from pathlib import Path

        creds_path = Path(Config.BASE_DIR) / "google_credentials.json"
        scopes = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
        creds = Credentials.from_service_account_file(str(creds_path), scopes=scopes)
        client = gspread.authorize(creds)
        sheet = client.open_by_key(sheet_id)
        worksheet = sheet.get_worksheet(0)
        data = worksheet.get_all_records()
        log.info(f"  Fetched {len(data)} rows from Google Sheets")
        return pd.DataFrame(data)
    except ImportError:
        raise ImportError("Install gspread: pip install gspread google-auth")


def _from_sqlite(db_path: str) -> pd.DataFrame:
    import sqlite3
    log.debug(f"Reading SQLite: {db_path}")
    conn = sqlite3.connect(db_path)
    df = pd.read_sql("SELECT * FROM ehr_orders", conn)
    conn.close()
    return df


def _from_mysql(conn_str: str) -> pd.DataFrame:
    try:
        import sqlalchemy
        engine = sqlalchemy.create_engine(conn_str)
        return pd.read_sql("SELECT * FROM ehr_orders", engine)
    except ImportError:
        raise ImportError("Install SQLAlchemy + mysql driver: pip install sqlalchemy pymysql")


# ── Normalizer ─────────────────────────────────────────────────────────────

def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """
    Strip whitespace, parse datetime columns, fill optional columns.
    """
    # Strip whitespace from string columns
    str_cols = df.select_dtypes(include="object").columns
    df[str_cols] = df[str_cols].apply(lambda c: c.str.strip() if c.dtype == "object" else c)

    # Parse datetime columns
    for col in [Config.COL_ORDERED_AT, Config.COL_REPORTED_AT]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
            null_count = df[col].isna().sum()
            if null_count:
                log.warning(f"  {null_count} unparseable datetime values in '{col}'")

    # Fill optional columns with 'Unknown' if missing
    for col in OPTIONAL_COLS:
        if col not in df.columns:
            df[col] = "Unknown"
            log.debug(f"  Optional column '{col}' not found — defaulted to 'Unknown'")

    # Rename columns to standard names if needed (case-insensitive)
    col_map = {}
    for std_col in REQUIRED_COLS + OPTIONAL_COLS:
        for actual_col in df.columns:
            if actual_col.lower().replace(" ", "_") == std_col.lower():
                if actual_col != std_col:
                    col_map[actual_col] = std_col
    if col_map:
        df = df.rename(columns=col_map)
        log.debug(f"  Renamed columns: {col_map}")

    return df
