# FastAPI routes & publishing endpoints
from fastapi import FastAPI, HTTPException
from app.schemas import PublishPostRequest, PublishPostResponse
from app.platforms import DRY_RUN, publish_to_platform

app = FastAPI(
    title="AI Social Media - Social Publisher Service",
    version="1.0.0",
)


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "publisher-service", "dry_run": DRY_RUN}


@app.post("/api/v1/publish", response_model=PublishPostResponse)
async def publish_post(req: PublishPostRequest):
    try:
        external_id, text = await publish_to_platform(req)
        return PublishPostResponse(
            post_id=req.post_id,
            platform=req.platform,
            status="PUBLISHED",
            dry_run=DRY_RUN,
            external_post_id=external_id,
            published_text=text,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Publish failed: {str(e)}")