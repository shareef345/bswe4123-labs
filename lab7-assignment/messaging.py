import os
import json
import time
import logging
import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD", "guest")

EXCHANGE_NAME = "exam_events"
EXCHANGE_TYPE = "topic"

QUEUES = {
    "notifier": "notifier_queue",
    "timetable": "timetable_queue"
}

ROUTING_KEY = "exam.scheduled"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def create_connection():
    credentials = pika.PlainCredentials(
        RABBITMQ_USER,
        RABBITMQ_PASSWORD
    )

    parameters = pika.ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
        heartbeat=60,
        blocked_connection_timeout=30,
        connection_attempts=3,
        retry_delay=2
    )

    return pika.BlockingConnection(parameters)


def setup_rabbitmq(channel):
    channel.exchange_declare(
        exchange=EXCHANGE_NAME,
        exchange_type=EXCHANGE_TYPE,
        durable=True
    )

    for consumer, queue_name in QUEUES.items():
        channel.queue_declare(
            queue=queue_name,
            durable=True
        )

        channel.queue_bind(
            exchange=EXCHANGE_NAME,
            queue=queue_name,
            routing_key=ROUTING_KEY
        )


def publish_event(event):
    last_error = None

    for attempt in range(3):
        connection = None

        try:
            connection = create_connection()
            channel = connection.channel()

            setup_rabbitmq(channel)

            channel.confirm_delivery()

            channel.basic_publish(
                exchange=EXCHANGE_NAME,
                routing_key=ROUTING_KEY,
                body=json.dumps(event).encode("utf-8"),
                properties=pika.BasicProperties(
                    delivery_mode=2,
                    content_type="application/json",
                    message_id=event["message_id"],
                    type=event["event_type"],
                    timestamp=int(event["created_at"])
                ),
                mandatory=True
            )

            logging.info(json.dumps({
                "event": "message_published",
                "message_id": event["message_id"],
                "event_type": event["event_type"]
            }))

            return True

        except Exception as error:
            last_error = error

            logging.error(json.dumps({
                "event": "publish_failed",
                "attempt": attempt + 1,
                "error": str(error)
            }))

            if attempt < 2:
                time.sleep(2 ** attempt)

        finally:
            if connection and connection.is_open:
                connection.close()

    raise RuntimeError(
        f"Could not publish message: {last_error}"
    )


def rabbitmq_is_ready():
    connection = None

    try:
        connection = create_connection()
        channel = connection.channel()

        channel.exchange_declare(
            exchange=EXCHANGE_NAME,
            exchange_type=EXCHANGE_TYPE,
            durable=True
        )

        return True

    except Exception as error:
        logging.warning(
            "RabbitMQ health check failed: %s",
            error
        )
        return False

    finally:
        if connection and connection.is_open:
            connection.close()


def get_queue_name(consumer):
    if consumer not in QUEUES:
        raise ValueError(
            f"Unknown consumer: {consumer}"
        )

    return QUEUES[consumer]


def consume_messages(consumer, callback):
    queue_name = get_queue_name(consumer)

    connection = create_connection()
    channel = connection.channel()

    setup_rabbitmq(channel)

    channel.basic_qos(prefetch_count=1)

    def on_message(ch, method, properties, body):
        try:
            event = json.loads(body.decode("utf-8"))

            callback(event)

            ch.basic_ack(
                delivery_tag=method.delivery_tag
            )

            logging.info(json.dumps({
                "event": "message_acknowledged",
                "consumer": consumer,
                "message_id": event.get("message_id")
            }))

        except Exception as error:
            logging.error(json.dumps({
                "event": "message_processing_failed",
                "consumer": consumer,
                "error": str(error)
            }))

            # Requeue the message after a processing failure.
            ch.basic_nack(
                delivery_tag=method.delivery_tag,
                requeue=True
            )

    channel.basic_consume(
        queue=queue_name,
        on_message_callback=on_message,
        auto_ack=False
    )

    logging.info(
        "Consumer %s is listening on %s",
        consumer,
        queue_name
    )

    try:
        channel.start_consuming()
    finally:
        if channel.is_open:
            channel.close()

        if connection.is_open:
            connection.close()