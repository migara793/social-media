# Pydantic request/response models
from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class GenerateAndScheduleRequest(BaseModel):
    topic: str
    platform: str
    tone: str = "professional"
    target_audience: str = "general audience"
    scheduled_at: datetime
    include_video: bool = False
    video_duration: str = "5s"


class MediaCallbackUpdate(BaseModel):
    media_url: Optional[str] = None
    media_type: Optional[str] = None
    media_status: str


class ScheduledPostResponse(BaseModel):
    id: int
    platform: str
    hook: str
    body: str
    call_to_action: str
    hashtags: List[str]
    status: str
    scheduled_at: datetime
    published_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
    media_url: Optional[str] = None
    media_type: Optional[str] = None
    media_status: Optional[str] = "NONE"