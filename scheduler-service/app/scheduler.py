import os
from datetime import datetime, timezone
import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from app.database import SessionLocal
from app.models import ScheduledPost

PUBLISHER_SERVICE_URL = os.getenv("PUBLISHER_SERVICE_URL", "http://127.0.0.1:8004")
scheduler = BackgroundScheduler()


def process_due_posts():
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        due_posts = (
            db.query(ScheduledPost)
            .filter(ScheduledPost.status == "SCHEDULED", ScheduledPost.scheduled_at <= now)
            .all()
        )
        for post in due_posts:
            payload = {
                "post_id": post.id,
                "platform": post.platform,
                "hook": post.hook,
                "body": post.body,
                "call_to_action": post.call_to_action,
                "hashtags": post.hashtags or [],
            }
            try:
                resp = httpx.post(f"{PUBLISHER_SERVICE_URL}/api/v1/publish", json=payload, timeout=30.0)
                resp.raise_for_status()
                result = resp.json()
                print(f"[SCHEDULER] Post #{post.id} published via publisher-service: {result['external_post_id']}")
                post.status = "PUBLISHED"
                post.published_at = now
            except Exception as e:
                print(f"[SCHEDULER] Failed to publish Post #{post.id}: {e}")
                post.status = "FAILED"
        if due_posts:
            db.commit()
    finally:
        db.close()


def start_scheduler():
    scheduler.add_job(process_due_posts, "interval", seconds=15, id="due_posts_job", replace_existing=True)
    scheduler.start()


def stop_scheduler():
    scheduler.shutdown(wait=False)