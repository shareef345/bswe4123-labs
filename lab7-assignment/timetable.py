import os
import json
import time
import logging

from pathlib import Path
from messaging import consume_messages

TIMETABLE_FILE = Path(
    os.getenv("TIMETABLE_FILE", "/app/data/timetable.json")
)

TIMETABLE_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def load_timetable():
    if not TIMETABLE_FILE.exists():
        return []

    try:
        with TIMETABLE_FILE.open(
            "r",
            encoding="utf-8"
        ) as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        return []


def save_timetable(exams):
    temporary_file = TIMETABLE_FILE.with_suffix(".tmp")

    with temporary_file.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            exams,
            file,
            indent=4
        )
        file.flush()
        os.fsync(file.fileno())

    temporary_file.replace(TIMETABLE_FILE)


def update_timetable(event):
    message_id = event["message_id"]
    exam = event["payload"]

    exams = load_timetable()

    # Avoid duplicate events.
    already_exists = any(
        item.get("message_id") == message_id
        or item.get("exam_id") == exam["exam_id"]
        for item in exams
    )

    if already_exists:
        logging.info(
            "Duplicate exam skipped: %s",
            exam["exam_id"]
        )
        return

    record = {
        "message_id": message_id,
        **exam
    }

    exams.append(record)

    exams.sort(
        key=lambda item: (
            item["date"],
            item["start_hour"]
        )
    )

    save_timetable(exams)

    logging.info(
        "Timetable updated for exam: %s",
        exam["exam_id"]
    )


def process_event(event):
    if event.get("event_type") != "exam.scheduled":
        raise ValueError("Invalid event type")

    if not event.get("message_id"):
        raise ValueError("Missing message_id")

    if not isinstance(event.get("payload"), dict):
        raise ValueError("Invalid event payload")

    update_timetable(event)


def main():
    logging.info("Timetable consumer started")

    while True:
        try:
            consume_messages(
                consumer="timetable",
                callback=process_event
            )

        except Exception:
            logging.exception(
                "Timetable connection failed. Restarting..."
            )
            time.sleep(5)


if __name__ == "__main__":
    main()