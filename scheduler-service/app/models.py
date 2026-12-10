# ScheduledPost table definition
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON
from app.database import Base


class ScheduledPost(Base):
    __tablename__ = "scheduled_posts"

    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String(32), nullable=False)
    hook = Column(Text, nullable=False)
    body = Column(Text, nullable=False)
    call_to_action = Column(Text, nullable=False)
    hashtags = Column(JSON, default=list)
    status = Column(String(20), default="SCHEDULED", index=True)  # SCHEDULED, PUBLISHED, FAILED
    scheduled_at = Column(DateTime(timezone=True), nullable=False, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    media_url = Column(String, nullable=True)
    media_type = Column(String, nullable=True)       # "video" or "image"
    media_status = Column(String, default="NONE")