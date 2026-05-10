"""
SchedulerService
================
Background scheduler (APScheduler) that:
  - Every N seconds -> IngestionService.run_full_cycle() (Zabbix -> DB)
  - After each successful ingestion -> AutoRemediationService.run(execute=True)

Start it via start_scheduler() in app.py startup handler.
Stop it via stop_scheduler() on shutdown.
"""

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from config import settings

logger = logging.getLogger(__name__)

# Singleton scheduler instance
_scheduler = BackgroundScheduler(timezone="UTC")


# ------------------------------------------------------------------ #
# Job functions (imported lazily to avoid circular imports at module  #
# load time)                                                          #
# ------------------------------------------------------------------ #

def _job_collect() -> None:
    """Pull raw metrics from Zabbix and save to DB (Time-Series)."""
    try:
        from services.ingestion_service import IngestionService
        svc = IngestionService()
        svc.run_full_cycle()
        logger.info("[Scheduler] Ingestion cycle completed.")
        _job_auto_remediation_after_ingestion()
    except Exception as exc:
        logger.error("[Scheduler] Ingestion job failed: %s", exc, exc_info=True)


def _job_auto_remediation_after_ingestion() -> None:
    """
    Run auto-remediation after a successful ingestion cycle.
    This keeps automation backend-driven even if frontend is closed.
    """
    if not settings.auto_remediation_run_after_ingestion:
        logger.info("[Scheduler] Auto-remediation after ingestion is disabled by config.")
        return

    if not settings.auto_remediation_enabled:
        logger.info("[Scheduler] Auto-remediation skipped (AUTO_REMEDIATION_ENABLED=false).")
        return

    try:
        from services.auto_remediation_service import AutoRemediationService

        auto_service = AutoRemediationService()
        result = auto_service.run(execute=True)

        skipped_reason = str(result.get("skipped_reason") or "").strip()
        selected_actions = int(result.get("selected_actions_count") or 0)
        success_count = int(result.get("success_count") or 0)
        failure_count = int(result.get("failure_count") or 0)

        if skipped_reason:
            logger.info("[Scheduler] Auto-remediation skipped: %s", skipped_reason)
            return

        logger.info(
            "[Scheduler] Auto-remediation completed: selected=%d success=%d failure=%d",
            selected_actions,
            success_count,
            failure_count,
        )
    except Exception as exc:
        logger.error("[Scheduler] Auto-remediation job failed: %s", exc, exc_info=True)


# ------------------------------------------------------------------ #
# Public API                                                         #
# ------------------------------------------------------------------ #

def start_scheduler(
    collect_interval_seconds: int = 30,
) -> None:
    """Register jobs and start the background scheduler."""
    if _scheduler.running:
        logger.warning("[Scheduler] Already running - skipping start.")
        return

    _scheduler.add_job(
        _job_collect,
        trigger=IntervalTrigger(seconds=collect_interval_seconds),
        id="ingestor",
        name="Zabbix -> DB History (Time-Series)",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    _scheduler.start()
    logger.info("[Scheduler] Started - collect every %ds", collect_interval_seconds)


def stop_scheduler() -> None:
    """Gracefully shut down the scheduler."""
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("[Scheduler] Stopped.")


def get_scheduler_status() -> dict:
    """Return current scheduler state (for the /collector/status endpoint)."""
    if not _scheduler.running:
        return {"running": False, "jobs": []}

    jobs = []
    for job in _scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run": str(job.next_run_time) if job.next_run_time else None,
        })

    return {"running": True, "jobs": jobs}
