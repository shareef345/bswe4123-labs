import argparse
import csv
import json
import os
import uuid

import requests


SCHEDULER_URL = os.getenv(
    "SCHEDULER_URL",
    "http://127.0.0.1:8001"
)

ROOM_SERVICE_URL = os.getenv(
    "ROOM_SERVICE_URL",
    "http://127.0.0.1:8000"
)

TIMEOUT = 10


def show_rooms():
    """Display all available rooms."""
    try:
        response = requests.get(
            f"{ROOM_SERVICE_URL}/rooms",
            timeout=TIMEOUT
        )
        response.raise_for_status()

        rooms = response.json()

        print("\nAvailable Rooms:")
        print(json.dumps(rooms, indent=4))

    except requests.RequestException as error:
        print(f"Could not retrieve rooms: {error}")


def show_timetable():
    """Display the current timetable."""
    try:
        response = requests.get(
            f"{SCHEDULER_URL}/timetable",
            timeout=TIMEOUT
        )

        if response.status_code == 404:
            print("Timetable endpoint is not available.")
            return

        response.raise_for_status()
        print(json.dumps(response.json(), indent=4))

    except requests.RequestException as error:
        print(f"Could not retrieve timetable: {error}")


def schedule_exam(exam):
    """Send one exam to the Exam Scheduler."""
    request_id = str(uuid.uuid4())

    headers = {
        "Idempotency-Key": exam["id"],
        "X-Request-ID": request_id
    }

    try:
        response = requests.post(
            f"{SCHEDULER_URL}/exams",
            json=exam,
            headers=headers,
            timeout=TIMEOUT
        )

        print(f"\nExam: {exam['id']}")
        print(f"Status Code: {response.status_code}")

        try:
            print(json.dumps(response.json(), indent=4))
        except ValueError:
            print(response.text)

        return response.status_code in (200, 201)

    except requests.RequestException as error:
        print(f"Scheduling failed: {error}")
        return False


def schedule_from_file(file_path):
    """Read exams from a JSON file and schedule them."""
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            exam = json.load(file)

        if not isinstance(exam, dict):
            print("The JSON file must contain one exam object.")
            return

        schedule_exam(exam)

    except (OSError, json.JSONDecodeError) as error:
        print(f"Could not read JSON file: {error}")


def batch_schedule(file_path):
    """Read and schedule multiple exams from a CSV file."""
    successful = 0
    failed = 0

    try:
        with open(
            file_path,
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:
            reader = csv.DictReader(file)

            for row in reader:
                exam = {
                    "id": row["id"],
                    "course_code": row["course_code"],
                    "day": row.get("day") or row.get("date"),
                    "start_hour": int(row["start_hour"]),
                    "end_hour": int(row["end_hour"]),
                    "students": int(row["students"])
                }

                if schedule_exam(exam):
                    successful += 1
                else:
                    failed += 1

    except (OSError, KeyError, ValueError) as error:
        print(f"Could not process CSV file: {error}")
        return

    print("\nBatch Scheduling Summary")
    print("------------------------")
    print(f"Successful: {successful}")
    print(f"Failed: {failed}")
    print(f"Total: {successful + failed}")


def main():
    parser = argparse.ArgumentParser(
        description="Exam Scheduling Client"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True
    )

    subparsers.add_parser("rooms")
    subparsers.add_parser("timetable")

    single_parser = subparsers.add_parser("schedule")
    single_parser.add_argument(
        "--file",
        required=True,
        help="JSON file containing one exam"
    )

    batch_parser = subparsers.add_parser("batch")
    batch_parser.add_argument(
        "--file",
        required=True,
        help="CSV file containing multiple exams"
    )

    args = parser.parse_args()

    if args.command == "rooms":
        show_rooms()

    elif args.command == "timetable":
        show_timetable()

    elif args.command == "schedule":
        schedule_from_file(args.file)

    elif args.command == "batch":
        batch_schedule(args.file)


if __name__ == "__main__":
    main()