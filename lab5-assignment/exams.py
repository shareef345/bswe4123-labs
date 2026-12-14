import argparse
import csv
import json
import logging
import uuid
import sys
import requests

from pathlib import Path


BASE_URL = "http://127.0.0.1:8001"

# Configure client logging
logging.basicConfig(
    filename="client.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def log_event(data):
    message = json.dumps(data)
    print(message)
    logging.info(message)


def send_request(method, endpoint, **kwargs):

    request_id = str(uuid.uuid4())

    headers = kwargs.pop("headers", {})
    headers["X-Request-ID"] = request_id

    response = requests.request(
        method,
        f"{BASE_URL}{endpoint}",
        headers=headers,
        timeout=15,
        **kwargs
    )

    log_event({
        "event": "client_request",
        "request_id": request_id,
        "method": method,
        "endpoint": endpoint,
        "status_code": response.status_code
    })

    return response


def show_rooms():

    response = send_request("GET", "/rooms")

    print("\nRooms:")

    try:
        print(json.dumps(response.json(), indent=4))
    except ValueError:
        print(response.text)

    return response.status_code


def schedule_exam(file_path, idempotency_key=None):

    with open(file_path, "r", encoding="utf-8") as file:
        exam_data = json.load(file)

    if idempotency_key is None:
        idempotency_key = str(uuid.uuid4())

    headers = {
        "Idempotency-Key": idempotency_key
    }

    response = send_request(
        "POST",
        "/exams",
        headers=headers,
        json=exam_data
    )

    print("\nSchedule result:")
    print("Status:", response.status_code)

    try:
        print(json.dumps(response.json(), indent=4))
    except ValueError:
        print(response.text)

    return response.status_code


def show_bookings():

    response = send_request("GET", "/bookings")

    print("\nBookings:")

    try:
        print(json.dumps(response.json(), indent=4))
    except ValueError:
        print(response.text)

    return response.status_code


def batch_schedule(file_path):

    success = 0
    failed = 0

    with open(file_path, "r", newline="", encoding="utf-8") as file:

        reader = csv.DictReader(file)

        for row in reader:

            exam_data = {
                "id": row["id"],
                "course_code": row["course_code"],
                "day": row["day"],
                "start_hour": int(row["start_hour"]),
                "end_hour": int(row["end_hour"]),
                "students": int(row["students"])
            }

            key = f"batch-{exam_data['id']}"

            response = send_request(
                "POST",
                "/exams",
                headers={
                    "Idempotency-Key": key
                },
                json=exam_data
            )

            if response.status_code == 201:
                success += 1
            else:
                failed += 1

            log_event({
                "event": "batch_result",
                "exam_id": exam_data["id"],
                "status_code": response.status_code
            })

    print("\nBatch Summary")
    print("Successful:", success)
    print("Failed:", failed)
    print("Total:", success + failed)

    return 0 if failed == 0 else 1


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

    schedule_parser = subparsers.add_parser("schedule")

    schedule_parser.add_argument(
        "--file",
        required=True,
        help="JSON exam file"
    )

    schedule_parser.add_argument(
        "--key",
        required=False,
        help="Optional Idempotency-Key"
    )

    batch_parser = subparsers.add_parser("batch")

    batch_parser.add_argument(
        "--file",
        required=True,
        help="CSV file containing exams"
    )

    args = parser.parse_args()

    if args.command == "rooms":
        show_rooms()

    elif args.command == "show":
        show_bookings()

    elif args.command == "schedule":
        schedule_exam(args.file, args.key)

    elif args.command == "batch":
        sys.exit(batch_schedule(args.file))


if __name__ == "__main__":
    main()