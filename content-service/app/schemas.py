# Pydantic request/response models
from typing import List, Literal
from pydantic import BaseModel, Field


class GeneratePostRequest(BaseModel):
    topic: str = Field(..., min_length=3, examples=["Launching our new AI analytics dashboard"])
    platform: Literal["linkedin", "x", "instagram"] = "linkedin"
    tone: Literal["professional", "casual", "witty", "educational"] = "professional"
    target_audience: str = Field(default="tech professionals", examples=["startup founders"])
    include_hashtags: bool = True


class GeneratedPostResponse(BaseModel):
    platform: str
    hook: str = Field(..., description="Attention-grabbing opening line")
    body: str = Field(..., description="Main post content tailored to platform limits")
    call_to_action: str = Field(..., description="Closing engagement prompt")
    hashtags: List[str] = Field(default_factory=list)
    estimated_char_count: int