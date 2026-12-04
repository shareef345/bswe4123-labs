import os
import re
import time
import json
import uuid
import httpx

from datetime import date
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator
from starlette.exceptions import HTTPException as StarletteHTTPException


app = FastAPI(title="Exam Scheduler Service - Lab 4")


# Configuration
ROOM_SERVICE_URL = os.getenv(
    "ROOM_SERVICE_URL",
    "http://127.0.0.1:8000"
)

REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "2"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))


# Temporary storage for request logs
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


# Middleware
@app.middleware("http")
async def observe_requests(request: Request, call_next):

    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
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


# Standard HTTP errors
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc):

    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))

    messages = {
        404: "Resource not found",
        409: "No suitable room is available or booking conflict",
        422: "Invalid exam data",
        502: "Room Booking Service returned a server error",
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


# Exam Model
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

        if not re.fullmatch(r"EXAM-\d{3}", self.id):
            errors.append(
                "Exam ID must follow the format EXAM-001"
            )

        if not re.fullmatch(r"[A-Z]{2,4}\d{3,4}", self.course_code):
            errors.append(
                "Course code must contain 2-4 uppercase letters followed by 3-4 digits"
            )

        if self.end_hour <= self.start_hour:
            errors.append(
                "End hour must be after start hour"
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


# Home
@app.get("/")
def home():
    return {
        "message": "Exam Scheduler Service is running"
    }


# Configuration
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

    for attempt in range(MAX_RETRIES + 1):

        try:
            response = client.request(
                method,
                url,
                headers={
                    **kwargs.pop("headers", {}),
                    "X-Request-ID": request_id
                },
                **kwargs
            )

            # Never retry client errors
            if 400 <= response.status_code < 500:
                return response

            # Retry server errors
            if response.status_code >= 500:
                response.raise_for_status()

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

            if isinstance(error, httpx.HTTPStatusError):
                if error.response.status_code < 500:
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

            delay = 0.5 * (2 ** attempt)

            write_log({
                "service": "exam_scheduler",
                "request_id": request_id,
                "event": "retry",
                "attempt": attempt + 1,
                "reason": str(error),
                "retry_delay_seconds": delay
            })

            time.sleep(delay)


# Check overlapping bookings
def is_overlapping(exam, booking):

    return (
        exam.day == booking["date"]
        and exam.start_hour < booking["end_hour"]
        and exam.end_hour > booking["start_hour"]
    )


# Create exam
@app.post("/exams", status_code=201)
def create_exam(exam: Exam, request: Request):

    request_id = request.state.request_id
    booking_id = exam.id.replace("EXAM-", "EXAM-")

    booking_data = {
        "id": booking_id,
        "room_id": "",
        "date": exam.day,
        "start_hour": exam.start_hour,
        "end_hour": exam.end_hour,
        "purpose": f"Exam {exam.course_code}"
    }

    try:

        with httpx.Client(timeout=REQUEST_TIMEOUT) as client:

            # Get rooms
            rooms_response = request_with_retry(
                client,
                "GET",
                f"{ROOM_SERVICE_URL}/rooms",
                request_id
            )

            rooms_response.raise_for_status()
            rooms = rooms_response.json()

            # Get bookings
            bookings_response = request_with_retry(
                client,
                "GET",
                f"{ROOM_SERVICE_URL}/bookings",
                request_id
            )

            bookings_response.raise_for_status()
            bookings = bookings_response.json()

            # Check duplicate exam
            for existing in bookings:

                if existing["id"] == booking_id:

                    if (
                        existing["date"] == exam.day
                        and existing["start_hour"] == exam.start_hour
                        and existing["end_hour"] == exam.end_hour
                        and existing["purpose"] == booking_data["purpose"]
                    ):
                        return {
                            "exam_id": exam.id,
                            "course_code": exam.course_code,
                            "room_id": existing["room_id"],
                            "message": "Exam was already booked"
                        }

                    raise HTTPException(
                        status_code=409,
                        detail="Exam ID already exists with different data"
                    )

            # Find available rooms
            available_rooms = []

            for room in rooms:

                if room["capacity"] < exam.students:
                    continue

                conflict = any(
                    booking["room_id"] == room["id"]
                    and is_overlapping(exam, booking)
                    for booking in bookings
                )

                if not conflict:
                    available_rooms.append(room)

            available_rooms.sort(
                key=lambda room: room["capacity"]
            )

            if not available_rooms:
                raise HTTPException(
                    status_code=409,
                    detail="No suitable room is available"
                )

            selected_room = available_rooms[0]
            booking_data["room_id"] = selected_room["id"]

            # Create booking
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

            booking_response.raise_for_status()

            return {
                "exam_id": exam.id,
                "course_code": exam.course_code,
                "room_id": selected_room["id"],
                "room_capacity": selected_room["capacity"],
                "message": "Exam booked successfully"
            }

    except HTTPException:
        raise

    except httpx.TimeoutException:

        raise HTTPException(
            status_code=504,
            detail="Room Booking Service request timed out"
        )

    except httpx.ConnectError:

        raise HTTPException(
            status_code=503,
            detail="Cannot connect to Room Booking Service"
        )

    except httpx.HTTPStatusError:

        raise HTTPException(
            status_code=502,
            detail="Room Booking Service returned an error"
        )

    except httpx.RequestError:

        raise HTTPException(
            status_code=503,
            detail="Room Booking Service connection failed"
        )