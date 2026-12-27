import os
import time
import json
import random
import logging
import argparse

from pathlib import Path
from messaging import (
    claim_message,
    acknowledge_message,
    reject_message,
    is_handled
)

FAILURE_RATE = float(os.getenv("NOTIFIER_FAILURE_RATE", "0.30"))
OUTBOX_FILE = Path(__file__).with_name("outbox.txt")

logging.basicConfig(
    filename="notifier.log",
    level=logging.INFO,
    format="%(asctime)s %(message)s"
)


def send_notification(message):
    message_id = message["message_id"]
    exam = message["payload"]

    if is_handled(message_id, "notifier"):
        return

    if random.random() < FAILURE_RATE:
        raise RuntimeError("Simulated temporary email failure")

    existing_ids = set()

    if OUTBOX_FILE.exists():
        with OUTBOX_FILE.open("r", encoding="utf-8") as file:
            for line in file:
                try:
                    existing_ids.add(json.loads(line)["message_id"])
                except (json.JSONDecodeError, KeyError):
                    continue

    if message_id not in existing_ids:
        record = {
            "message_id": message_id,
            "exam_id": exam["exam_id"],
            "course_code": exam["course_code"],
            "date": exam["date"],
            "start_hour": exam["start_hour"],
            "end_hour": exam["end_hour"],
            "room_id": exam["room_id"],
            "message": (
                f"Exam {exam['course_code']} scheduled on "
                f"{exam['date']} in room {exam['room_id']}."
            )
        }

        with OUTBOX_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")


def process_one():
    message = claim_message("notifier")

    if message is None:
        return False

    try:
        send_notification(message)
        acknowledge_message(message, "notifier")

        logging.info(json.dumps({
            "event": "notification_sent",
            "message_id": message["message_id"],
            "attempt": message["attempt"]
        }))

    except Exception as error:
        reject_message(message, "notifier", error)

        logging.error(json.dumps({
            "event": "notification_failed",
            "message_id": message["message_id"],
            "attempt": message["attempt"],
            "error": str(error)
        }))

    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll", type=float, default=1.0)
    args = parser.parse_args()

    print("Notifier consumer started")

    while True:
        found = process_one()

        if args.once:
            break

        if not found:
            time.sleep(args.poll)


if __name__ == "__main__":
    main()