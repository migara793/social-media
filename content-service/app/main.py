import logging
import uuid
from contextlib import asynccontextmanager
from typing import Dict, Optional

import httpx
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.video_gen import create_and_upload_video
from app.worker import start_video_consumer

load_dotenv()
logger = logging.getLogger("uvicorn.error")

# In-memory job tracker for manual HTTP-triggered status checks
MEDIA_JOBS: Dict[str, dict] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    rmq_conn = await start_video_consumer()
    try:
        yield
    finally:
        await rmq_conn.close()


app = FastAPI(
    title="AI Social Media - Content & Media Service",
    version="2.1.0",
    lifespan=lifespan,
)


class VideoGenerationRequest(BaseModel):
    prompt: str = Field(..., min_length=5)
    platform: str = "x"
    duration: str = "5s"
    resolution: str = "720p"
    callback_url: Optional[str] = None


def _run_video_job(job_id: str, req: VideoGenerationRequest) -> None:
    MEDIA_JOBS[job_id]["status"] = "PROCESSING"
    try:
        result = create_and_upload_video(
            prompt=req.prompt,
            platform=req.platform,
            duration=req.duration,
            resolution=req.resolution,
        )
        MEDIA_JOBS[job_id].update({"status": "COMPLETED", **result})
        logger.info("Video job %s completed: %s", job_id, result["media_url"])

        if req.callback_url:
            httpx.patch(
                req.callback_url,
                json={
                    "media_url": result["media_url"],
                    "media_type": "video",
                    "media_status": "READY",
                },
                timeout=15.0,
            )
    except Exception as exc:
        logger.exception("Video job %s failed", job_id)
        MEDIA_JOBS[job_id].update({"status": "FAILED", "error": str(exc)})
        if req.callback_url:
            try:
                httpx.patch(
                    req.callback_url,
                    json={"media_status": "FAILED"},
                    timeout=15.0,
                )
            except Exception:
                logger.exception("Failed to send failure callback for job %s", job_id)


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "content-service"}


@app.post("/api/v1/media/video", status_code=202)
def generate_video_async(req: VideoGenerationRequest, background_tasks: BackgroundTasks):
    job_id = uuid.uuid4().hex
    MEDIA_JOBS[job_id] = {"job_id": job_id, "status": "PENDING", "media_url": None}
    background_tasks.add_task(_run_video_job, job_id, req)
    return {"job_id": job_id, "status": "PENDING"}


@app.get("/api/v1/media/jobs/{job_id}")
def get_media_job(job_id: str):
    if job_id not in MEDIA_JOBS:
        raise HTTPException(status_code=404, detail="Media job not found")
    return MEDIA_JOBS[job_id]