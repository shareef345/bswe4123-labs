import os
import time
import json
import uuid
import logging
import hashlib
import threading
import requests

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from messaging import publish_event, get_statistics

app = FastAPI(title="Exam Scheduler Service")

ROOM_SERVICE_URL = os.getenv(
    "ROOM_SERVICE_URL", "http://127.0.0.1:8000"
)
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "2"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

logging.basicConfig(
    filename="scheduler.log",
    level=logging.INFO,
    format="%(asctime)s %(message)s"
)

idempotency_records = {}
idempotency_lock = threading.Lock()


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    start = time.time()

    response = await call_next(request)

    logging.info(json.dumps({
        "service": "scheduler",
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": round((time.time() - start) * 1000, 2)
    }))

    response.headers["X-Request-ID"] = request_id
    return response


class Exam(BaseModel):
    id: str = Field(pattern=r"^EXAM-\d{3,}$")
    course_code: str = Field(pattern=r"^[A-Z]{2,4}\d{3,4}$")
    date: str
    start_hour: int = Field(ge=8, le=19)
    end_hour: int = Field(ge=9, le=20)
    students: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_exam(self):
        if self.end_hour <= self.start_hour:
            raise ValueError("end_hour must be greater than start_hour")
        return self


def request_with_retry(method, url, **kwargs):
    last_error = None

    for attempt in range(MAX_RETRIES):
        try:
            response = requests.request(
                method,
                url,
                timeout=REQUEST_TIMEOUT,
                **kwargs
            )

            if response.status_code >= 500:
                last_error = f"Server error: {response.status_code}"
            else:
                return response

        except requests.RequestException as error:
            last_error = str(error)

        logging.warning(json.dumps({
            "event": "request_retry",
            "attempt": attempt + 1,
            "url": url,
            "error": str(last_error)
        }))

        if attempt < MAX_RETRIES - 1:
            time.sleep(0.5 * (2 ** attempt))

    raise HTTPException(
        status_code=503,
        detail=f"Room Booking Service unavailable: {last_error}"
    )


def exam_fingerprint(exam):
    content = json.dumps(
        exam.model_dump(),
        sort_keys=True
    )
    return hashlib.sha256(content.encode()).hexdigest()


def perform_booking(exam, request_id):
    rooms_response = request_with_retry(
        "GET",
        f"{ROOM_SERVICE_URL}/rooms",
        headers={"X-Request-ID": request_id}
    )

    bookings_response = request_with_retry(
        "GET",
        f"{ROOM_SERVICE_URL}/bookings",
        headers={"X-Request-ID": request_id}
    )

    rooms = rooms_response.json()
    bookings = bookings_response.json()

    booking_id = f"EXAM-{exam.id}"
    purpose = f"Exam {exam.course_code}"

    for booking in bookings:
        if booking["id"] == booking_id:
            if (
                booking["date"] == exam.date
                and booking["start_hour"] == exam.start_hour
                and booking["end_hour"] == exam.end_hour
                and booking["purpose"] == purpose
            ):
                room = next(
                    (r for r in rooms if r["id"] == booking["room_id"]),
                    None
                )
                return booking, room

            raise HTTPException(
                status_code=409,
                detail="Exam booking ID already exists with different data"
            )

    suitable_rooms = [
        room for room in rooms
        if room["capacity"] >= exam.students
    ]

    suitable_rooms.sort(key=lambda room: room["capacity"])

    for room in suitable_rooms:
        booking_data = {
            "id": booking_id,
            "room_id": room["id"],
            "date": exam.date,
            "start_hour": exam.start_hour,
            "end_hour": exam.end_hour,
            "purpose": purpose
        }

        response = request_with_retry(
            "PUT",
            f"{ROOM_SERVICE_URL}/bookings/{booking_id}",
            json=booking_data,
            headers={"X-Request-ID": request_id}
        )

        if response.status_code in (200, 201):
            return response.json(), room

        if response.status_code == 409:
            continue

        if response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="Room not found"
            )

        raise HTTPException(
            status_code=response.status_code,
            detail=response.text
        )

    raise HTTPException(
        status_code=409,
        detail="No available room with enough capacity"
    )


@app.get("/")
def home():
    return {"message": "Exam Scheduler Service is running"}


@app.get("/config")
def get_config():
    return {
        "room_service_url": ROOM_SERVICE_URL,
        "request_timeout": REQUEST_TIMEOUT,
        "max_retries": MAX_RETRIES
    }


@app.get("/events/stats")
def event_statistics():
    return get_statistics()


@app.post("/exams", status_code=201)
def create_exam(
    exam: Exam,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key"
    ),
    request_id: str = Header(
        default="scheduler-request",
        alias="X-Request-ID"
    )
):
    if not idempotency_key.strip():
        raise HTTPException(
            status_code=422,
            detail="Idempotency-Key cannot be empty"
        )

    fingerprint = exam_fingerprint(exam)

    with idempotency_lock:
        previous = idempotency_records.get(idempotency_key)

        if previous:
            if previous["fingerprint"] != fingerprint:
                raise HTTPException(
                    status_code=422,
                    detail="Idempotency key reused with different exam data"
                )

            return previous["response"]

        booking, room = perform_booking(exam, request_id)

        event_payload = {
            "exam_id": exam.id,
            "course_code": exam.course_code,
            "date": exam.date,
            "start_hour": exam.start_hour,
            "end_hour": exam.end_hour,
            "students": exam.students,
            "room_id": booking["room_id"],
            "room_building": room["building"] if room else "Unknown",
            "room_capacity": room["capacity"] if room else 0
        }

        message_id = publish_event(event_payload)

        result = {
            "message": "Exam booked and event published successfully",
            "exam": event_payload,
            "message_id": message_id,
            "event_type": "exam.scheduled"
        }

        idempotency_records[idempotency_key] = {
            "fingerprint": fingerprint,
            "response": result
        }

        logging.info(json.dumps({
            "event": "exam_event_published",
            "message_id": message_id,
            "exam_id": exam.id
        }))

        return result