import time
import json
import logging
import argparse

from pathlib import Path
from messaging import (
    claim_message,
    acknowledge_message,
    reject_message,
    is_handled
)

TIMETABLE_FILE = Path(__file__).with_name("timetable.json")

logging.basicConfig(
    filename="timetable.log",
    level=logging.INFO,
    format="%(asctime)s %(message)s"
)


def load_timetable():
    if not TIMETABLE_FILE.exists():
        return []

    try:
        with TIMETABLE_FILE.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        return []


def save_timetable(exams):
    temporary_file = TIMETABLE_FILE.with_suffix(".tmp")

    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(exams, file, indent=4)

    temporary_file.replace(TIMETABLE_FILE)


def add_exam(message):
    message_id = message["message_id"]

    if is_handled(message_id, "timetable"):
        return

    exams = load_timetable()

    already_exists = any(
        exam.get("message_id") == message_id
        or exam.get("exam_id") == message["payload"]["exam_id"]
        for exam in exams
    )

    if not already_exists:
        record = {
            "message_id": message_id,
            **message["payload"]
        }

        exams.append(record)
        exams.sort(
            key=lambda exam: (
                exam["date"],
                exam["start_hour"]
            )
        )
        save_timetable(exams)


def process_one():
    message = claim_message("timetable")

    if message is None:
        return False

    try:
        add_exam(message)
        acknowledge_message(message, "timetable")

        logging.info(json.dumps({
            "event": "timetable_updated",
            "message_id": message["message_id"],
            "exam_id": message["payload"]["exam_id"],
            "attempt": message["attempt"]
        }))

    except Exception as error:
        reject_message(message, "timetable", error)

        logging.error(json.dumps({
            "event": "timetable_failed",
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

    print("Timetable consumer started")

    while True:
        found = process_one()

        if args.once:
            break

        if not found:
            time.sleep(args.poll)


if __name__ == "__main__":
    main()