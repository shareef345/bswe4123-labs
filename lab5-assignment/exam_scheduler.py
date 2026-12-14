import os
import re
import time
import json
import uuid
import hashlib
import threading
import httpx

from datetime import date
from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator
from starlette.exceptions import HTTPException as StarletteHTTPException


app = FastAPI(title="Exam Scheduler Service - Lab 5")

ROOM_SERVICE_URL = os.getenv(
    "ROOM_SERVICE_URL",
    "http://127.0.0.1:8000"
)

REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "3"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

# Store idempotency keys and their responses
idempotency_records = {}
idempotency_lock = threading.Lock()


def write_log(data):
    print(json.dumps(data, default=str), flush=True)


def error_response(request_id, code, message, details=None):
    return {
        "request_id": request_id,
        "error": {
            "code": code,
            "message": message,
            "details": details or []
        }
    }


# Request ID and JSON logging
@app.middleware("http")
async def observe_requests(request: Request, call_next):

    request_id = request.headers.get(
        "X-Request-ID"
    ) or str(uuid.uuid4())

    request.state.request_id = request_id

    start_time = time.perf_counter()
    status_code = 500

    try:
        response = await call_next(request)

        response.headers["X-Request-ID"] = request_id

        status_code = response.status_code

        return response

    finally:
        duration_ms = round(
            (time.perf_counter() - start_time) * 1000, 2
        )

        write_log({
            "service": "exam_scheduler",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": status_code,
            "duration_ms": duration_ms
        })


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc):

    request_id = getattr(
        request.state, "request_id", str(uuid.uuid4())
    )

    messages = {
        404: "Resource not found",
        409: "No suitable room is available or booking conflict",
        422: "Invalid exam data",
        502: "Room Booking Service returned an error after retries",
        503: "Room Booking Service is unavailable",
        504: "Room Booking Service timed out"
    }

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(
            request_id,
            f"HTTP_{exc.status_code}",
            messages.get(exc.status_code, str(exc.detail)),
            [str(exc.detail)]
        )
    )


# Exam model and validation
class Exam(BaseModel):

    id: str
    course_code: str
    day: str
    start_hour: int = Field(ge=8, le=19)
    end_hour: int = Field(ge=9, le=20)
    students: int = Field(ge=1, le=500)

    @model_validator(mode="after")
    def validate_exam(self):

        errors = []

        if not re.fullmatch(r"EXAM-\d{3,}", self.id):
            errors.append(
                "Exam ID must follow the format EXAM-001"
            )

        if not re.fullmatch(
            r"[A-Z]{2,4}\d{3,4}", self.course_code
        ):
            errors.append(
                "Course code must contain 2-4 uppercase letters followed by 3-4 digits"
            )

        if self.end_hour <= self.start_hour:
            errors.append(
                "End hour must be after the start hour"
            )

        try:
            exam_date = date.fromisoformat(self.day)

            if exam_date < date.today():
                errors.append(
                    "Exam date cannot be in the past"
                )

        except ValueError:
            errors.append(
                "Exam date must use YYYY-MM-DD format"
            )

        if errors:
            raise ValueError("; ".join(errors))

        return self


@app.get("/")
def home():
    return {
        "message": "Exam Scheduler Service is running"
    }


@app.get("/config")
def get_config():

    return {
        "room_service_url": ROOM_SERVICE_URL,
        "request_timeout": REQUEST_TIMEOUT,
        "max_retries": MAX_RETRIES
    }


# Retry function
def request_with_retry(
    client,
    method,
    url,
    request_id,
    **kwargs
):

    headers = dict(kwargs.pop("headers", {}))

    for attempt in range(MAX_RETRIES + 1):

        try:

            response = client.request(
                method,
                url,
                headers={
                    **headers,
                    "X-Request-ID": request_id
                },
                **kwargs
            )

            if response.status_code >= 500:
                response.raise_for_status()

            if attempt > 0:

                write_log({
                    "service": "exam_scheduler",
                    "request_id": request_id,
                    "event": "retry_success",
                    "attempt": attempt + 1,
                    "status_code": response.status_code
                })

            return response

        except (
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.HTTPStatusError
        ) as error:

            if (
                isinstance(error, httpx.HTTPStatusError)
                and error.response.status_code < 500
            ):
                raise

            if attempt == MAX_RETRIES:

                write_log({
                    "service": "exam_scheduler",
                    "request_id": request_id,
                    "event": "retry_exhausted",
                    "attempt": attempt + 1,
                    "reason": str(error)
                })

                raise

            delay = 0.25 * (2 ** attempt)

            write_log({
                "service": "exam_scheduler",
                "request_id": request_id,
                "event": "retry",
                "attempt": attempt + 1,
                "reason": str(error),
                "retry_delay_seconds": delay
            })

            time.sleep(delay)


# Check if two exams overlap
def is_overlapping(exam, booking):

    return (
        exam.day == booking["date"]
        and exam.start_hour < booking["end_hour"]
        and exam.end_hour > booking["start_hour"]
    )


# Perform the actual booking
def perform_booking(exam, request_id):

    booking_id = exam.id
    booking_purpose = f"Exam {exam.course_code}"

    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:

        # Get available rooms
        rooms_response = request_with_retry(
            client,
            "GET",
            f"{ROOM_SERVICE_URL}/rooms",
            request_id
        )

        if rooms_response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail="Could not retrieve rooms"
            )

        rooms = rooms_response.json()

        # Get existing bookings
        bookings_response = request_with_retry(
            client,
            "GET",
            f"{ROOM_SERVICE_URL}/bookings",
            request_id
        )

        if bookings_response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail="Could not retrieve bookings"
            )

        bookings = bookings_response.json()

        # Check if this exam was already booked
        for old in bookings:

            if old["id"] == booking_id:

                same = (
                    old["date"] == exam.day
                    and old["start_hour"] == exam.start_hour
                    and old["end_hour"] == exam.end_hour
                    and old["purpose"] == booking_purpose
                )

                if same:

                    return {
                        "exam_id": exam.id,
                        "course_code": exam.course_code,
                        "room_id": old["room_id"],
                        "message": "Exam was already booked"
                    }

                raise HTTPException(
                    status_code=409,
                    detail="Exam ID already exists with different data"
                )

        # Find suitable rooms
        suitable_rooms = []

        for room in rooms:

            if room["capacity"] < exam.students:
                continue

            conflict = any(
                booking["room_id"] == room["id"]
                and is_overlapping(exam, booking)
                for booking in bookings
            )

            if not conflict:
                suitable_rooms.append(room)

        suitable_rooms.sort(
            key=lambda room: room["capacity"]
        )

        if not suitable_rooms:

            raise HTTPException(
                status_code=409,
                detail="No suitable room is available"
            )

        selected_room = suitable_rooms[0]

        booking_data = {
            "id": booking_id,
            "room_id": selected_room["id"],
            "date": exam.day,
            "start_hour": exam.start_hour,
            "end_hour": exam.end_hour,
            "purpose": booking_purpose
        }

        # Create the booking
        booking_response = request_with_retry(
            client,
            "PUT",
            f"{ROOM_SERVICE_URL}/bookings/{booking_id}",
            request_id,
            json=booking_data
        )

        if booking_response.status_code == 409:

            raise HTTPException(
                status_code=409,
                detail="Room booking conflict"
            )

        if booking_response.status_code >= 500:

            raise HTTPException(
                status_code=502,
                detail="Room Booking Service returned a server error"
            )

        if booking_response.status_code >= 400:

            raise HTTPException(
                status_code=502,
                detail="Room Booking Service rejected the booking"
            )

        return {
            "exam_id": exam.id,
            "course_code": exam.course_code,
            "room_id": selected_room["id"],
            "room_capacity": selected_room["capacity"],
            "message": "Exam booked successfully"
        }


# POST exam with Idempotency-Key
@app.post("/exams", status_code=201)
def create_exam(
    exam: Exam,
    request: Request,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key"
    )
):

    request_id = request.state.request_id

    # The client should always send an idempotency key
    if not idempotency_key:

        raise HTTPException(
            status_code=422,
            detail="Idempotency-Key header is required"
        )

    # Create a fingerprint of the request body
    fingerprint = hashlib.sha256(
        exam.model_dump_json().encode("utf-8")
    ).hexdigest()

    # Protect the idempotency records
    with idempotency_lock:

        saved = idempotency_records.get(idempotency_key)

        # Same key and same body: return saved response
        if saved:

            if saved["fingerprint"] != fingerprint:

                raise HTTPException(
                    status_code=422,
                    detail="Idempotency-Key was already used with a different request body"
                )

            write_log({
                "service": "exam_scheduler",
                "request_id": request_id,
                "event": "idempotency_replay",
                "idempotency_key": idempotency_key
            })

            return saved["response"]

        # New key: perform booking
        try:

            result = perform_booking(exam, request_id)

        except HTTPException:
            raise

        except httpx.TimeoutException:

            raise HTTPException(
                status_code=504,
                detail="Room Booking Service timed out"
            )

        except httpx.ConnectError:

            raise HTTPException(
                status_code=503,
                detail="Cannot connect to Room Booking Service"
            )

        except httpx.HTTPStatusError:

            raise HTTPException(
                status_code=502,
                detail="Room Booking Service returned an error after retries"
            )

        except httpx.RequestError:

            raise HTTPException(
                status_code=503,
                detail="Room Booking Service connection failed"
            )

        # Save successful result
        idempotency_records[idempotency_key] = {
            "fingerprint": fingerprint,
            "response": result
        }

        return result