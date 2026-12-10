import logging
import os
import re
import subprocess
import tempfile
import time
from google import genai
from app.storage import upload_video_file

logger = logging.getLogger("uvicorn.error")

TEXT_MODEL = os.getenv("TEXT_MODEL", "gemini-3.5-flash-lite")
VIDEO_MODEL = os.getenv("VIDEO_MODEL", "gemini-omni-1.2-flash")
VIDEO_DRY_RUN = os.getenv("VIDEO_DRY_RUN", "true").lower() == "true"

PLATFORM_ASPECT_RATIOS = {
    "x": "16:9",
    "linkedin": "16:9",
    "youtube": "16:9",
    "instagram": "9:16",
    "tiktok": "9:16",
}


def _extract_file_name(uri: str) -> str:
    """Normalize a Gemini file URI (e.g. .../v1beta/files/abc:download?alt=media) to 'files/abc'."""
    match = re.search(r"(files/[A-Za-z0-9_-]+)", uri)
    if not match:
        raise ValueError(f"Could not extract file resource name from URI: {uri}")
    return match.group(1)


def _generate_dry_run_mp4(output_path: str, aspect_ratio: str, duration_sec: int) -> None:
    size = "720x1280" if aspect_ratio == "9:16" else "1280x720"
    cmd = [
        "ffmpeg",
        "-y",
        "-f", "lavfi",
        "-i", f"testsrc2=size={size}:rate=24:duration={duration_sec}",
        "-f", "lavfi",
        "-i", f"sine=frequency=440:duration={duration_sec}",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-shortest",
        output_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _build_cinematic_prompt(
    client: genai.Client,
    raw_context: str,
    platform: str,
    aspect_ratio: str,
    duration: str,
) -> str:
    director_instruction = f"""
You are a commercial video director. Convert the following social media post into ONE concrete, filmable {duration} video prompt ({aspect_ratio} for {platform}).

Rules:
- Describe physical subjects, specific actions, environment, lighting, and camera movement (e.g., slow dolly-in, macro close-up, over-the-shoulder shot).
- Translate abstract tech/business concepts into clear visual metaphors or real-world scenes (e.g., a developer at a glowing dual-monitor desk, glowing data streams flowing into sleek server racks, a steaming coffee cup next to a clean terminal).
- Do NOT ask for readable text, captions, or logos inside the video (video models distort text).
- Include brief ambient sound/audio cues.
- Output ONLY the final prompt in 2-3 vivid sentences.

Post context:
{raw_context}
"""
    try:
        resp = client.models.generate_content(
            model=TEXT_MODEL,
            contents=director_instruction,
        )
        cinematic = (resp.text or "").strip()
        return cinematic if cinematic else raw_context
    except Exception as exc:
        logger.warning("Visual Director prompt rewrite failed, falling back to raw prompt: %s", exc)
        return raw_context


def _generate_with_gemini_omni(
    prompt: str,
    output_path: str,
    platform: str,
    aspect_ratio: str,
    duration: str,
    resolution: str,
) -> tuple[str, str]:
    client = genai.Client(
        api_key=os.getenv("GEMINI_API_KEY"),
        http_options={"api_version": "v1beta"},
    )
    try:
        cinematic_prompt = _build_cinematic_prompt(
            client=client,
            raw_context=prompt,
            platform=platform,
            aspect_ratio=aspect_ratio,
            duration=duration,
        )
        logger.info("Cinematic video prompt [%s/%s]: %s", platform, aspect_ratio, cinematic_prompt)

        interaction = client.interactions.create(
            api_version="v1beta",
            model=VIDEO_MODEL,
            input=cinematic_prompt,
            response_format={
                "type": "video",
                "delivery": "uri",
                "duration": duration,
                "resolution": resolution,
                "aspect_ratio": aspect_ratio,
            },
            store=True,
            timeout=180,
            automatic_continuation=False,
        )

        # Locate the generated video URI from the interaction outputs
        video_uri = None
        for output in getattr(interaction, "outputs", []) or []:
            if getattr(output, "type", None) == "video" and getattr(output, "uri", None):
                video_uri = output.uri
                break

        if not video_uri:
            raise RuntimeError(f"No video URI returned in interaction {interaction.id}")

        file_name = _extract_file_name(video_uri)

        # Poll until the file is active and ready to download
        for _ in range(30):
            file_info = client.files.get(name=file_name)
            state = getattr(file_info, "state", None)
            if state is None or str(state).endswith("ACTIVE"):
                break
            time.sleep(5)

        video_bytes = client.files.download(file=file_name)
        with open(output_path, "wb") as f:
            f.write(video_bytes)

        return interaction.id, cinematic_prompt
    finally:
        client.close()


def create_and_upload_video(
    prompt: str,
    platform: str = "x",
    duration: str = "5s",
    resolution: str = "720p",
) -> dict:
    aspect_ratio = PLATFORM_ASPECT_RATIOS.get(platform.lower(), "16:9")
    duration_sec = int(re.sub(r"\D", "", duration) or "5")

    with tempfile.TemporaryDirectory() as tmpdir:
        local_mp4 = os.path.join(tmpdir, "output.mp4")

        if VIDEO_DRY_RUN:
            _generate_dry_run_mp4(local_mp4, aspect_ratio, duration_sec)
            interaction_id = "dry-run-ffmpeg"
            cinematic_prompt = prompt
        else:
            interaction_id, cinematic_prompt = _generate_with_gemini_omni(
                prompt=prompt,
                output_path=local_mp4,
                platform=platform,
                aspect_ratio=aspect_ratio,
                duration=duration,
                resolution=resolution,
            )

        media_url = upload_video_file(local_mp4)

    return {
        "media_url": media_url,
        "media_type": "video/mp4",
        "aspect_ratio": aspect_ratio,
        "interaction_id": interaction_id,
        "cinematic_prompt": cinematic_prompt,
    }