import logging
import threading
from datetime import datetime, timezone
from backend.app.core.database import SessionLocal
from backend.app.models.entities import Campaign, NewsletterCampaign, ProspectTargetedEmail
from backend.app.services.campaign_service import execute_campaign
from backend.app.services.newsletter_service import execute_newsletter_campaign
from backend.app.services.prospect_service import dispatch_targeted_email
from backend.app.services.email_job_worker import process_due_email_jobs

logger = logging.getLogger("trevasq.scheduler")

_stop_event = threading.Event()
_worker_thread = None


def check_and_execute_scheduled_campaigns():
    """Checks for due scheduled campaigns, newsletter campaigns, and prospect follow-ups."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        now_naive = now.replace(tzinfo=None)

        # 1. Product Campaigns
        due_campaigns = db.query(Campaign).filter(
            Campaign.status == "scheduled",
            Campaign.scheduled_at <= now_naive,
        ).all()

        for c in due_campaigns:
            logger.info(f"Triggering scheduled campaign ID {c.id}: {c.name}")
            try:
                execute_campaign(db, c.id)
            except Exception as e:
                logger.error(f"Error executing scheduled campaign {c.id}: {e}")
                c.status = "failed"
                db.commit()

        # 2. General Newsletter Campaigns
        due_newsletters = db.query(NewsletterCampaign).filter(
            NewsletterCampaign.status == "scheduled",
            NewsletterCampaign.scheduled_at <= now_naive,
        ).all()

        for nc in due_newsletters:
            logger.info(f"Triggering scheduled newsletter campaign ID {nc.id}: {nc.name}")
            try:
                execute_newsletter_campaign(db, nc.id)
            except Exception as e:
                logger.error(f"Error executing scheduled newsletter {nc.id}: {e}")
                nc.status = "failed"
                db.commit()

        # 3. Scheduled Priority Prospect Follow-Ups
        due_prospect_emails = db.query(ProspectTargetedEmail).filter(
            ProspectTargetedEmail.status == "scheduled",
            ProspectTargetedEmail.scheduled_at <= now_naive,
        ).all()

        for pe in due_prospect_emails:
            logger.info(f"Triggering scheduled prospect email ID {pe.id}")
            try:
                dispatch_targeted_email(
                    db,
                    email_id=pe.id,
                    actor_email=pe.approved_by or "scheduler@trevasq.com",
                    require_preapproved=True,
                )
            except Exception as e:
                logger.error(f"Error executing scheduled prospect email {pe.id}: {e}")
                pe.status = "failed"
                pe.error_message = str(e)
                db.commit()

        # 4. Retry / Scheduled Email Jobs Queue
        retried = process_due_email_jobs(db, limit=25)
        if retried:
            logger.info(f"Processed {retried} due/retrying EmailJob items")
    except Exception as e:
        logger.error(f"Scheduler execution error: {e}")
    finally:
        db.close()


def _scheduler_loop():
    logger.info("Background campaign scheduler loop running (10s interval)...")
    while not _stop_event.is_set():
        try:
            check_and_execute_scheduled_campaigns()
        except Exception as e:
            logger.error(f"Error in scheduler tick: {e}")
        _stop_event.wait(10)
    logger.info("Background campaign scheduler loop stopped.")


def start_scheduler():
    global _worker_thread
    if _worker_thread is None or not _worker_thread.is_alive():
        _stop_event.clear()
        _worker_thread = threading.Thread(
            target=_scheduler_loop, daemon=True, name="CampaignSchedulerThread"
        )
        _worker_thread.start()
        logger.info("Background campaign scheduler thread started")


def shutdown_scheduler():
    _stop_event.set()
    logger.info("Background campaign scheduler signal sent to stop")
