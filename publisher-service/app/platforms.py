# Social media platform publishing integrations
import os
import uuid
import httpx
from dotenv import load_dotenv
from app.schemas import PublishPostRequest

load_dotenv()

DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"


def format_post_text(req: PublishPostRequest) -> str:
    clean_tags = []
    for tag in req.hashtags:
        t = tag.strip().strip("'\"")
        if t:
            clean_tags.append(t if t.startswith("#") else f"#{t}")
    tags_str = " ".join(clean_tags)
    parts = [req.hook, req.body, req.call_to_action, tags_str]
    return "\n\n".join(p for p in parts if p).strip()


async def publish_to_platform(req: PublishPostRequest) -> tuple[str, str]:
    text = format_post_text(req)
    platform = req.platform.lower()

    if DRY_RUN:
        mock_id = f"mock_{platform}_{uuid.uuid4().hex[:10]}"
        print(f"[DRY RUN] Published Post #{req.post_id} to {platform} ({mock_id}):\n{text}\n")
        return mock_id, text

    if platform == "x":
        token = os.getenv("X_ACCESS_TOKEN")
        if not token:
            raise ValueError("X_ACCESS_TOKEN is not set")
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.x.com/2/tweets",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={"text": text[:280]},
            )
            resp.raise_for_status()
            return resp.json()["data"]["id"], text

    if platform == "linkedin":
        token = os.getenv("LINKEDIN_ACCESS_TOKEN")
        author_urn = os.getenv("LINKEDIN_AUTHOR_URN")
        if not token or not author_urn:
            raise ValueError("LINKEDIN_ACCESS_TOKEN or LINKEDIN_AUTHOR_URN is not set")
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.linkedin.com/rest/posts",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Linkedin-Version": "202610",
                    "X-Restli-Protocol-Version": "2.0.0",
                },
                json={
                    "author": author_urn,
                    "commentary": text,
                    "visibility": "PUBLIC",
                    "distribution": {"feedDistribution": "MAIN_FEED"},
                    "lifecycleState": "PUBLISHED",
                },
            )
            resp.raise_for_status()
            return resp.headers.get("x-restli-id", "linkedin_ok"), text

    raise ValueError(f"Unsupported platform: {req.platform}")