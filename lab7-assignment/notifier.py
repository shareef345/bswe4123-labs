import os
import json
import time
import random
import logging

from pathlib import Path
from messaging import consume_messages

FAILURE_RATE = float(
    os.getenv("NOTIFIER_FAILURE_RATE", "0.30")
)

OUTBOX_FILE = Path(
    os.getenv("OUTBOX_FILE", "/app/data/outbox.txt")
)

OUTBOX_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def send_notification(event):
    message_id = event["message_id"]
    exam = event["payload"]

    # Simulate temporary email delivery failure.
    if random.random() < FAILURE_RATE:
        raise RuntimeError(
            "Simulated temporary email failure"
        )

    # Check whether this event was already processed.
    existing_ids = set()

    if OUTBOX_FILE.exists():
        with OUTBOX_FILE.open(
            "r",
            encoding="utf-8"
        ) as file:
            for line in file:
                try:
                    record = json.loads(line)
                    existing_ids.add(
                        record["message_id"]
                    )
                except (json.JSONDecodeError, KeyError):
                    continue

    if message_id in existing_ids:
        logging.info(
            "Duplicate notification skipped: %s",
            message_id
        )
        return

    notification = {
        "message_id": message_id,
        "exam_id": exam["exam_id"],
        "course_code": exam["course_code"],
        "date": exam["date"],
        "start_hour": exam["start_hour"],
        "end_hour": exam["end_hour"],
        "room_id": exam["room_id"],
        "message": (
            f"Your {exam['course_code']} exam is scheduled "
            f"on {exam['date']} from "
            f"{exam['start_hour']} to {exam['end_hour']} "
            f"in room {exam['room_id']}."
        )
    }

    with OUTBOX_FILE.open(
        "a",
        encoding="utf-8"
    ) as file:
        file.write(
            json.dumps(notification) + "\n"
        )
        file.flush()
        os.fsync(file.fileno())

    logging.info(
        "Notification saved: %s",
        message_id
    )


def process_event(event):
    if event.get("event_type") != "exam.scheduled":
        raise ValueError("Invalid event type")

    if not event.get("message_id"):
        raise ValueError("Missing message_id")

    if not isinstance(event.get("payload"), dict):
        raise ValueError("Invalid event payload")

    send_notification(event)


def main():
    logging.info(
        "Notifier worker started. Failure rate: %s",
        FAILURE_RATE
    )

    while True:
        try:
            consume_messages(
                consumer="notifier",
                callback=process_event
            )
        except Exception:
            logging.exception(
                "Notifier connection failed. Restarting..."
            )
            time.sleep(5)


if __name__ == "__main__":
    main()