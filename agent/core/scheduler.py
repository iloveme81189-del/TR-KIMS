"""
TR-KIMS AI Agent — Scheduler
Supports local cron-style scheduling (no paid services).
Works identically on Windows, Linux, Mac, Docker, and Cloud Run.
"""

import schedule
import time
import threading
from datetime import datetime
from typing import Callable

from agent.core.logger import get_logger

log = get_logger("agent.scheduler")


class AgentScheduler:
    """
    Wraps the `schedule` library to run the agent on a recurring basis.
    Also supports one-shot immediate execution.
    """

    def __init__(self, run_time: str = "06:00", timezone_note: str = "local time"):
        """
        Args:
            run_time: "HH:MM" string for daily run time (local time)
            timezone_note: Human-readable timezone label for logs
        """
        self.run_time = run_time
        self.timezone_note = timezone_note
        self._stop_event = threading.Event()

    def start(self, job: Callable, run_now: bool = False):
        """
        Schedule `job` to run daily at `run_time`.

        Args:
            job: The callable to execute (agent pipeline function)
            run_now: If True, execute once immediately before scheduling
        """
        if run_now:
            log.info("▶  Running agent immediately (--now flag)")
            self._execute(job)

        schedule.every().day.at(self.run_time).do(self._execute, job)
        log.info(f"📅 Agent scheduled daily at {self.run_time} ({self.timezone_note})")
        log.info("   Press Ctrl+C to stop")

        try:
            while not self._stop_event.is_set():
                schedule.run_pending()
                time.sleep(30)
        except KeyboardInterrupt:
            log.info("🛑 Scheduler stopped by user")

    def stop(self):
        self._stop_event.set()
        schedule.clear()

    @staticmethod
    def _execute(job: Callable):
        log.info(f"⚡ Agent triggered at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        try:
            job()
            log.info("✅ Agent run completed successfully")
        except Exception as e:
            log.error(f"❌ Agent run failed: {e}", exc_info=True)

    @staticmethod
    def get_cron_expression(run_time: str) -> str:
        """Convert HH:MM to cron expression for GitHub Actions / Cloud Scheduler."""
        h, m = run_time.split(":")
        return f"{m} {h} * * *"
