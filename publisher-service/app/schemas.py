# Pydantic request/response models
from typing import List, Optional
from pydantic import BaseModel, Field


class PublishPostRequest(BaseModel):
    post_id: int
    platform: str
    hook: str
    body: str
    call_to_action: str
    hashtags: List[str] = Field(default_factory=list)


class PublishPostResponse(BaseModel):
    post_id: int
    platform: str
    status: str
    dry_run: bool
    external_post_id: Optional[str] = None
    published_text: str