import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime
from typing import List, Optional

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.broker import publish_video_job
from app.database import Base, engine, get_db
from app.models import ScheduledPost
from app.scheduler import start_scheduler, stop_scheduler
from app.schemas import (
    GenerateAndScheduleRequest,
    MediaCallbackUpdate,
    ScheduledPostResponse,
)

load_dotenv()
logger = logging.getLogger("uvicorn.error")

SCHEDULER_INTERNAL_URL = os.getenv(
    "SCHEDULER_PUBLIC_INTERNAL_URL", "http://scheduler-service:8003"
)
ORCHESTRATOR_SERVICE_URL = os.getenv(
    "ORCHESTRATOR_SERVICE_URL",
    os.getenv("ORCHESTRATOR_URL", "http://agent-orchestrator:8005"),
)


class PostUpdateRequest(BaseModel):
    hook: Optional[str] = None
    body: Optional[str] = None
    call_to_action: Optional[str] = None
    hashtags: Optional[List[str]] = None
    scheduled_at: Optional[datetime] = None


class RegenerateVideoRequest(BaseModel):
    custom_prompt: Optional[str] = None
    duration: str = "5s"


def _parse_final_post(final_post: str) -> tuple[str, str, str, list[str]]:
    """Split a formatted post into (hook, body, call_to_action, hashtags)."""
    hashtags = re.findall(r"#\w+", final_post)

    # Split into non-empty paragraphs and strip trailing hashtag-only lines
    paragraphs = [p.strip() for p in final_post.strip().split("\n\n") if p.strip()]
    if paragraphs and all(word.startswith("#") for word in paragraphs[-1].split()):
        paragraphs.pop()

    if not paragraphs:
        return final_post.strip(), final_post.strip(), "", hashtags
    if len(paragraphs) == 1:
        return paragraphs[0], paragraphs[0], "", hashtags
    if len(paragraphs) == 2:
        return paragraphs[0], paragraphs[0], paragraphs[1], hashtags

    hook = paragraphs[0]
    call_to_action = paragraphs[-1]
    body = "\n\n".join(paragraphs[1:-1])
    return hook, body, call_to_action, hashtags


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title="AI Social Media - Post Scheduler Service",
    version="1.2.0",
    lifespan=lifespan,
)


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "scheduler-service"}


@app.post("/api/v1/schedule/generate", response_model=ScheduledPostResponse)
async def generate_and_schedule_post(
    req: GenerateAndScheduleRequest,
    db: Session = Depends(get_db),
):
    target_audience = getattr(req, "target_audience", "general audience")
    payload = {
        "topic": req.topic,
        "platform": req.platform,
        "tone": req.tone,
        "target_audience": target_audience,
    }

    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(
                f"{ORCHESTRATOR_SERVICE_URL}/api/v1/orchestrate",
                json=payload,
            )
            resp.raise_for_status()
            generated = resp.json()
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=502,
            detail=f"agent-orchestrator call failed: {type(e).__name__} - {repr(e)}",
        )

    hook, body, call_to_action, hashtags = _parse_final_post(generated["final_post"])
    logger.info(
        "Generated post [%s] (approved=%s, revisions=%s):\n%s",
        generated["platform"],
        generated.get("critic_approved"),
        generated.get("revision_count"),
        generated["final_post"],
    )

    post = ScheduledPost(
        platform=generated["platform"],
        hook=hook,
        body=body,
        call_to_action=call_to_action,
        hashtags=hashtags,
        status="PENDING_APPROVAL",
        scheduled_at=req.scheduled_at,
        media_status="NONE",
    )
    db.add(post)
    db.commit()
    db.refresh(post)

    if req.include_video:
        post.media_status = "PENDING"
        post.media_type = "video"
        db.commit()
        db.refresh(post)

        video_prompt = (
            f"Topic: {req.topic}\n"
            f"Tone: {req.tone} | Audience: {target_audience}\n"
            f"Hook: {hook}\n"
            f"Body: {body}"
        )
        try:
            await publish_video_job(
                {
                    "post_id": post.id,
                    "prompt": video_prompt,
                    "platform": req.platform,
                    "duration": req.video_duration,
                    "callback_url": f"{SCHEDULER_INTERNAL_URL}/api/v1/posts/{post.id}/media",
                }
            )
        except Exception as e:
            logger.error("Failed to enqueue video job for post %s: %r", post.id, e)
            post.media_status = "FAILED"
            db.commit()
            db.refresh(post)

    return post


@app.get("/api/v1/posts", response_model=List[ScheduledPostResponse])
def list_scheduled_posts(
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(ScheduledPost)
    if status:
        query = query.filter(ScheduledPost.status == status)
    return query.order_by(ScheduledPost.scheduled_at.desc()).all()


@app.patch("/api/v1/posts/{post_id}", response_model=ScheduledPostResponse)
def update_post(
    post_id: int,
    req: PostUpdateRequest,
    db: Session = Depends(get_db),
):
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")
    if post.status == "PUBLISHED":
        raise HTTPException(status_code=400, detail="Cannot edit an already published post")

    if req.hook is not None:
        post.hook = req.hook.strip()
    if req.body is not None:
        post.body = req.body.strip()
    if req.call_to_action is not None:
        post.call_to_action = req.call_to_action.strip()
    if req.hashtags is not None:
        post.hashtags = [
            tag if tag.startswith("#") else f"#{tag}"
            for tag in (t.strip() for t in req.hashtags)
            if tag
        ]
    if req.scheduled_at is not None:
        post.scheduled_at = req.scheduled_at

    db.commit()
    db.refresh(post)
    return post


@app.post("/api/v1/posts/{post_id}/approve", response_model=ScheduledPostResponse)
def approve_post(
    post_id: int,
    db: Session = Depends(get_db),
):
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")
    if post.status not in ("PENDING_APPROVAL", "DRAFT", "FAILED"):
        raise HTTPException(
            status_code=400,
            detail=f"Post cannot be approved from status '{post.status}'",
        )
    if post.media_status == "PENDING":
        raise HTTPException(
            status_code=409,
            detail="Video is still generating. Wait until it finishes before approving.",
        )

    post.status = "SCHEDULED"
    db.commit()
    db.refresh(post)
    return post


@app.post("/api/v1/posts/{post_id}/regenerate-video", response_model=ScheduledPostResponse)
async def regenerate_video(
    post_id: int,
    req: RegenerateVideoRequest,
    db: Session = Depends(get_db),
):
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")
    if post.status == "PUBLISHED":
        raise HTTPException(status_code=400, detail="Cannot regenerate video for a published post")

    prompt = req.custom_prompt or f"Hook: {post.hook}\nBody: {post.body}"

    post.media_status = "PENDING"
    post.media_type = "video"
    post.media_url = None
    db.commit()
    db.refresh(post)

    try:
        await publish_video_job(
            {
                "post_id": post.id,
                "prompt": prompt,
                "platform": post.platform,
                "duration": req.duration,
                "callback_url": f"{SCHEDULER_INTERNAL_URL}/api/v1/posts/{post.id}/media",
            }
        )
    except Exception as e:
        logger.error("Failed to enqueue video regeneration for post %s: %r", post.id, e)
        post.media_status = "FAILED"
        db.commit()
        db.refresh(post)
        raise HTTPException(status_code=502, detail="Failed to enqueue video regeneration")

    return post


@app.patch("/api/v1/posts/{post_id}/media", response_model=ScheduledPostResponse)
def update_post_media(
    post_id: int,
    payload: MediaCallbackUpdate,
    db: Session = Depends(get_db),
):
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    if payload.media_url is not None:
        post.media_url = payload.media_url
    if payload.media_type is not None:
        post.media_type = payload.media_type
    post.media_status = payload.media_status

    db.commit()
    db.refresh(post)
    logger.info(
        "Updated media for post #%s: status=%s, url=%s",
        post.id,
        post.media_status,
        post.media_url,
    )
    return post


@app.delete("/api/v1/posts/{post_id}", status_code=204)
def delete_post(post_id: int, db: Session = Depends(get_db)):
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")
    db.delete(post)
    db.commit()
    return None