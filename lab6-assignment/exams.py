import argparse
import csv
import json
import logging
import uuid
import requests

from pathlib import Path

SCHEDULER_URL = "http://127.0.0.1:8001"
ROOM_SERVICE_URL = "http://127.0.0.1:8000"

logging.basicConfig(
    filename="client.log",
    level=logging.INFO,
    format="%(asctime)s %(message)s"
)


def schedule_exam(exam):
    key = f"exam-{exam['id']}"

    try:
        response = requests.post(
            f"{SCHEDULER_URL}/exams",
            json=exam,
            headers={
                "Idempotency-Key": key,
                "X-Request-ID": str(uuid.uuid4())
            },
            timeout=10
        )

        logging.info(json.dumps({
            "operation": "schedule",
            "exam_id": exam["id"],
            "status": response.status_code
        }))

        print(exam["id"], response.status_code, response.text)
        return response.status_code in (200, 201)

    except requests.RequestException as error:
        logging.error(json.dumps({
            "operation": "schedule",
            "exam_id": exam["id"],
            "error": str(error)
        }))
        print("Request failed:", error)
        return False


def show_rooms():
    try:
        response = requests.get(
            f"{ROOM_SERVICE_URL}/rooms",
            timeout=5
        )
        print(json.dumps(response.json(), indent=4))
    except requests.RequestException as error:
        print("Could not retrieve rooms:", error)


def show_bookings():
    try:
        response = requests.get(
            f"{ROOM_SERVICE_URL}/bookings",
            timeout=5
        )
        print(json.dumps(response.json(), indent=4))
    except requests.RequestException as error:
        print("Could not retrieve bookings:", error)


def show_timetable():
    path = Path(__file__).with_name("timetable.json")

    if not path.exists():
        print("Timetable file does not exist yet.")
        return

    with path.open("r", encoding="utf-8") as file:
        print(json.dumps(json.load(file), indent=4))


def show_statistics():
    try:
        response = requests.get(
            f"{SCHEDULER_URL}/events/stats",
            timeout=5
        )
        print(json.dumps(response.json(), indent=4))
    except requests.RequestException as error:
        print("Could not retrieve statistics:", error)


def run_batch(csv_file):
    path = Path(csv_file)

    if not path.exists():
        print("CSV file not found:", path)
        return

    total = 0
    successful = 0
    failed = 0

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            total += 1

            exam = {
                "id": row["id"],
                "course_code": row["course_code"],
                "date": row["date"],
                "start_hour": int(row["start_hour"]),
                "end_hour": int(row["end_hour"]),
                "students": int(row["students"])
            }

            if schedule_exam(exam):
                successful += 1
            else:
                failed += 1

    print("\nBatch Results")
    print("Total:", total)
    print("Successful:", successful)
    print("Failed:", failed)


def main():
    parser = argparse.ArgumentParser(
        description="Exam Scheduler Client"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True
    )

    subparsers.add_parser("rooms")
    subparsers.add_parser("show")
    subparsers.add_parser("stats")
    subparsers.add_parser("timetable")

    schedule_parser = subparsers.add_parser("schedule")
    schedule_parser.add_argument("--file", required=True)

    batch_parser = subparsers.add_parser("batch")
    batch_parser.add_argument("--file", required=True)

    args = parser.parse_args()

    if args.command == "rooms":
        show_rooms()

    elif args.command == "show":
        show_bookings()

    elif args.command == "stats":
        show_statistics()

    elif args.command == "timetable":
        show_timetable()

    elif args.command == "schedule":
        with open(args.file, "r", encoding="utf-8") as file:
            exam = json.load(file)
        schedule_exam(exam)

    elif args.command == "batch":
        run_batch(args.file)


if __name__ == "__main__":
    main()