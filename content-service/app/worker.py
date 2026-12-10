import asyncio
import json
import logging
import os
import aio_pika
import httpx
from app.video_gen import create_and_upload_video

logger = logging.getLogger("uvicorn.error")

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/")
VIDEO_QUEUE = "video.generate"
VIDEO_DLQ = "video.generate.dlq"
MAX_RETRIES = 2


async def _send_callback(callback_url: str, payload: dict) -> None:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.patch(callback_url, json=payload)
        resp.raise_for_status()


async def _handle_message(message: aio_pika.IncomingMessage) -> None:
    payload = json.loads(message.body.decode("utf-8"))
    post_id = payload.get("post_id")
    callback_url = payload.get("callback_url")

    try:
        logger.info("Processing queued video job for post_id=%s", post_id)

        # Run blocking FFmpeg / Gemini SDK call in a worker thread
        result = await asyncio.to_thread(
            create_and_upload_video,
            prompt=payload["prompt"],
            platform=payload.get("platform", "x"),
            duration=payload.get("duration", "5s"),
        )

        if callback_url:
            await _send_callback(
                callback_url,
                {
                    "media_url": result["media_url"],
                    "media_type": result["media_type"],
                    "media_status": "READY",
                },
            )

        await message.ack()
        logger.info("Completed video job for post_id=%s", post_id)

    except Exception as exc:
        logger.exception("Video job failed for post_id=%s: %s", post_id, exc)
        if callback_url:
            try:
                await _send_callback(callback_url, {"media_status": "FAILED"})
            except Exception:
                logger.warning("Failed to send FAILED callback for post_id=%s", post_id)

        # Reject without requeue so RabbitMQ routes it to video.generate.dlq
        await message.reject(requeue=False)


async def start_video_consumer() -> aio_pika.RobustConnection:
    # Retry connection on startup while RabbitMQ finishes booting
    for attempt in range(1, 11):
        try:
            connection = await aio_pika.connect_robust(RABBITMQ_URL)
            break
        except Exception as exc:
            logger.warning("RabbitMQ not ready (attempt %d/10): %s", attempt, exc)
            await asyncio.sleep(3)
    else:
        raise RuntimeError("Could not connect to RabbitMQ after 10 attempts")

    channel = await connection.channel()
    # Process 1 video render at a time per container to protect CPU/API quota
    await channel.set_qos(prefetch_count=1)

    await channel.declare_queue(VIDEO_DLQ, durable=True)
    queue = await channel.declare_queue(
        VIDEO_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": VIDEO_DLQ,
        },
    )

    await queue.consume(_handle_message)
    logger.info("RabbitMQ consumer listening on queue '%s'", VIDEO_QUEUE)
    return connection