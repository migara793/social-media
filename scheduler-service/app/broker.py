import json
import os
import aio_pika

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/")
VIDEO_QUEUE = "video.generate"
VIDEO_DLQ = "video.generate.dlq"


async def publish_video_job(payload: dict) -> None:
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    async with connection:
        channel = await connection.channel()

        # Declare DLQ and main durable queue
        await channel.declare_queue(VIDEO_DLQ, durable=True)
        await channel.declare_queue(
            VIDEO_QUEUE,
            durable=True,
            arguments={
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": VIDEO_DLQ,
            },
        )

        message = aio_pika.Message(
            body=json.dumps(payload).encode("utf-8"),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            content_type="application/json",
        )
        await channel.default_exchange.publish(message, routing_key=VIDEO_QUEUE)