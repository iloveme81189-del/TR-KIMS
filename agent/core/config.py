"""
TR-KIMS AI Agent — Configuration Manager
Loads all environment variables and detects runtime environment.
Zero-budget: all defaults point to free-tier services.
"""

import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Load .env file if it exists (local development)
_env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_env_path, override=False)


def detect_environment() -> str:
    """Detect where the agent is running."""
    if os.getenv("GITHUB_ACTIONS"):
        return "github_actions"
    if os.getenv("GOOGLE_CLOUD_PROJECT"):
        return "google_cloud_run"
    if os.getenv("RAILWAY_ENVIRONMENT"):
        return "railway"
    if os.getenv("RENDER"):
        return "render"
    return "local"


class Config:
    """Central configuration object for the TR-KIMS AI Agent."""

    # ── Runtime ────────────────────────────────────────────────────────────
    ENV: str = detect_environment()
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    BASE_DIR: Path = Path(__file__).resolve().parents[2]
    DATA_DIR: Path = BASE_DIR / "data"
    OUTPUT_DIR: Path = BASE_DIR / "output"
    LOGS_DIR: Path = BASE_DIR / "logs"

    # ── AI / LLM ───────────────────────────────────────────────────────────
    # Free: Google AI Studio — https://aistudio.google.com (1M tokens/day)
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    # ── EHR Data Input ─────────────────────────────────────────────────────
    # Supported: "excel", "csv", "google_sheets", "sqlite", "mysql"
    DATA_SOURCE_TYPE: str = os.getenv("DATA_SOURCE_TYPE", "excel")
    DATA_FILE_PATH: str = os.getenv("DATA_FILE_PATH", str(BASE_DIR / "data" / "ehr_data.xlsx"))
    GOOGLE_SHEET_ID: str = os.getenv("GOOGLE_SHEET_ID", "")
    GOOGLE_SHEET_RANGE: str = os.getenv("GOOGLE_SHEET_RANGE", "Sheet1!A1:Z")
    DB_CONNECTION_STRING: str = os.getenv("DB_CONNECTION_STRING", "")

    # ── TAT Configuration ──────────────────────────────────────────────────
    # SLA thresholds in minutes
    TAT_SLA_ROUTINE: int = int(os.getenv("TAT_SLA_ROUTINE", "120"))    # 2 hours
    TAT_SLA_URGENT: int = int(os.getenv("TAT_SLA_URGENT", "60"))       # 1 hour
    TAT_SLA_STAT: int = int(os.getenv("TAT_SLA_STAT", "30"))           # 30 minutes

    # Expected column names in input data (can be overridden via env)
    COL_SAMPLE_ID: str = os.getenv("COL_SAMPLE_ID", "sample_id")
    COL_TEST_NAME: str = os.getenv("COL_TEST_NAME", "test_name")
    COL_ORDERED_AT: str = os.getenv("COL_ORDERED_AT", "ordered_at")
    COL_REPORTED_AT: str = os.getenv("COL_REPORTED_AT", "reported_at")
    COL_BRANCH: str = os.getenv("COL_BRANCH", "branch")
    COL_DEPARTMENT: str = os.getenv("COL_DEPARTMENT", "department")
    COL_PRIORITY: str = os.getenv("COL_PRIORITY", "priority")
    COL_DOCTOR: str = os.getenv("COL_DOCTOR", "doctor")

    # ── Scheduling ─────────────────────────────────────────────────────────
    SCHEDULE_ENABLED: bool = os.getenv("SCHEDULE_ENABLED", "true").lower() == "true"
    SCHEDULE_CRON: str = os.getenv("SCHEDULE_CRON", "0 6 * * *")  # Daily 6 AM
    SCHEDULE_TIME_LOCAL: str = os.getenv("SCHEDULE_TIME_LOCAL", "06:00")

    # ── Notifications ──────────────────────────────────────────────────────
    # Email (Gmail SMTP — free)
    EMAIL_ENABLED: bool = os.getenv("EMAIL_ENABLED", "false").lower() == "true"
    EMAIL_SENDER: str = os.getenv("EMAIL_SENDER", "")
    EMAIL_PASSWORD: str = os.getenv("EMAIL_PASSWORD", "")
    EMAIL_RECIPIENTS: list = json.loads(os.getenv("EMAIL_RECIPIENTS", "[]"))

    # Telegram Bot (free — unlimited messages)
    TELEGRAM_ENABLED: bool = os.getenv("TELEGRAM_ENABLED", "false").lower() == "true"
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_IDS: list = json.loads(os.getenv("TELEGRAM_CHAT_IDS", "[]"))

    # ── Output ─────────────────────────────────────────────────────────────
    GENERATE_PDF: bool = os.getenv("GENERATE_PDF", "true").lower() == "true"
    GENERATE_HTML: bool = os.getenv("GENERATE_HTML", "true").lower() == "true"
    REPORT_TITLE: str = os.getenv("REPORT_TITLE", "DIS TAT Report")
    HOSPITAL_NAME: str = os.getenv("HOSPITAL_NAME", "TR-KIMS Hospital")
    REPORT_LOGO_PATH: str = os.getenv("REPORT_LOGO_PATH", "")

    # ── Storage ────────────────────────────────────────────────────────────
    MEMORY_DB_PATH: str = os.getenv("MEMORY_DB_PATH", str(BASE_DIR / "agent_memory.db"))

    @classmethod
    def ensure_dirs(cls):
        """Create all required directories."""
        for d in [cls.DATA_DIR, cls.OUTPUT_DIR, cls.LOGS_DIR]:
            d.mkdir(parents=True, exist_ok=True)

    @classmethod
    def validate(cls) -> list[str]:
        """Return list of warnings for missing critical config."""
        warnings = []
        if not cls.GEMINI_API_KEY:
            warnings.append("⚠️  GEMINI_API_KEY not set — AI insights will be disabled")
        if cls.EMAIL_ENABLED and not cls.EMAIL_SENDER:
            warnings.append("⚠️  EMAIL_ENABLED=true but EMAIL_SENDER not set")
        if cls.TELEGRAM_ENABLED and not cls.TELEGRAM_BOT_TOKEN:
            warnings.append("⚠️  TELEGRAM_ENABLED=true but TELEGRAM_BOT_TOKEN not set")
        return warnings

    vault = None

    @classmethod
    def init_vault(cls):
        """Prompt for password and unlock APIKeyVault."""
        if cls.vault is not None:
            return
        
        import sys
        # ensure root is in path to import encrypt_keys
        root_dir = str(cls.BASE_DIR)
        if root_dir not in sys.path:
            sys.path.insert(0, root_dir)
            
        try:
            from encrypt_keys import APIKeyVault
            import getpass
            
            vault_file = str(cls.BASE_DIR / "api_vault.enc")
            salt_file = str(cls.BASE_DIR / "vault_salt.bin")
            
            cls.vault = APIKeyVault(vault_file=vault_file, salt_file=salt_file)
            
            pwd = os.getenv("MASTER_PASSWORD")
            if pwd:
                cls.vault.unlock(pwd)
            else:
                print("\n=== TR-KIMS API Vault ===")
                while True:
                    pwd = getpass.getpass("Enter Master Password to unlock API keys: ")
                    try:
                        cls.vault.unlock(pwd)
                        break
                    except ValueError:
                        print("❌ Incorrect password. Please try again.")
        except Exception as e:
            print(f"Failed to unlock vault: {e}")
            cls.vault = None

    @classmethod
    def get_vault_key(cls, model_name: str) -> str:
        if cls.vault:
            return cls.vault.get_key(model_name)
        return ""

    @classmethod
    def summary(cls) -> dict:
        return {
            "environment": cls.ENV,
            "data_source": cls.DATA_SOURCE_TYPE,
            "ai_enabled": bool(cls.GEMINI_API_KEY),
            "email_alerts": cls.EMAIL_ENABLED,
            "telegram_alerts": cls.TELEGRAM_ENABLED,
            "pdf_report": cls.GENERATE_PDF,
            "html_dashboard": cls.GENERATE_HTML,
        }
