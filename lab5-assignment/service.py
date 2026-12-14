import os
import time
import json
import uuid
import random
import asyncio
from datetime import date
from typing import Dict

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator
from starlette.exceptions import HTTPException as StarletteHTTPException


app = FastAPI(title="Campus Room Booking Service - Lab 5")

ROOM_SERVICE_DELAY = float(os.getenv("ROOM_SERVICE_DELAY", "0"))
ROOM_FAILURE_RATE = max(
    0.0,
    min(1.0, float(os.getenv("ROOM_FAILURE_RATE", "0")))
)

rooms: Dict[str, "Room"] = {}
bookings: Dict[str, "Booking"] = {}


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


@app.middleware("http")
async def observe_requests(request: Request, call_next):

    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id

    start_time = time.perf_counter()
    status_code = 500

    try:
        if ROOM_SERVICE_DELAY > 0:
            await asyncio.sleep(ROOM_SERVICE_DELAY)

        if random.random() < ROOM_FAILURE_RATE:
            response = JSONResponse(
                status_code=500,
                content=error_response(
                    request_id,
                    "ROOM_SERVICE_FAILURE",
                    "Simulated Room Booking Service failure"
                )
            )
        else:
            response = await call_next(request)

        response.headers["X-Request-ID"] = request_id
        status_code = response.status_code
        return response

    except Exception:
        response = JSONResponse(
            status_code=500,
            content=error_response(
                request_id,
                "INTERNAL_SERVER_ERROR",
                "An unexpected server error occurred"
            )
        )
        response.headers["X-Request-ID"] = request_id
        status_code = 500
        return response

    finally:
        duration_ms = round(
            (time.perf_counter() - start_time) * 1000, 2
        )

        write_log({
            "service": "room_booking",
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

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(
            request_id,
            f"HTTP_{exc.status_code}",
            str(exc.detail),
            [str(exc.detail)]
        )
    )


class Room(BaseModel):
    id: str
    building: str
    capacity: int = Field(gt=0)


class Booking(BaseModel):
    id: str
    room_id: str
    date: str
    start_hour: int = Field(ge=8, le=19)
    end_hour: int = Field(ge=9, le=20)
    purpose: str

    @model_validator(mode="after")
    def validate_booking(self):

        if self.end_hour <= self.start_hour:
            raise ValueError(
                "End hour must be after start hour"
            )

        if not self.id.startswith("EXAM-"):
            raise ValueError(
                "Booking ID must start with EXAM-"
            )

        if not self.purpose.startswith("Exam "):
            raise ValueError(
                "Purpose must contain a course code"
            )

        try:
            booking_date = date.fromisoformat(self.date)
        except ValueError:
            raise ValueError(
                "Date must use YYYY-MM-DD format"
            )

        if booking_date < date.today():
            raise ValueError(
                "Booking date cannot be in the past"
            )

        return self


@app.get("/")
def home():
    return {
        "message": "Campus Room Booking Service is running"
    }


@app.post("/rooms", status_code=201)
def create_room(room: Room):

    if room.id in rooms:
        raise HTTPException(
            status_code=409,
            detail="Room already exists"
        )

    rooms[room.id] = room
    return room


@app.get("/rooms")
def get_rooms():
    return list(rooms.values())


@app.get("/rooms/{room_id}")
def get_room(room_id: str):

    if room_id not in rooms:
        raise HTTPException(
            status_code=404,
            detail="Room not found"
        )

    return rooms[room_id]


@app.put("/bookings/{booking_id}", status_code=201)
def create_booking(
    booking_id: str,
    booking: Booking,
    response: Response
):

    if booking.id != booking_id:
        raise HTTPException(
            status_code=422,
            detail="Booking ID does not match URL"
        )

    if booking_id in bookings:

        if bookings[booking_id] == booking:
            response.status_code = 200
            return bookings[booking_id]

        raise HTTPException(
            status_code=409,
            detail="Booking ID already exists with different data"
        )

    if booking.room_id not in rooms:
        raise HTTPException(
            status_code=404,
            detail="Room not found"
        )

    for existing in bookings.values():

        if (
            existing.room_id == booking.room_id
            and existing.date == booking.date
            and booking.start_hour < existing.end_hour
            and booking.end_hour > existing.start_hour
        ):
            raise HTTPException(
                status_code=409,
                detail="Room is already booked during this time"
            )

    bookings[booking_id] = booking
    return bookings[booking_id]


@app.get("/bookings")
def get_bookings():
    return list(bookings.values())


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: str):

    if booking_id not in bookings:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    return bookings[booking_id]


@app.delete("/bookings/{booking_id}", status_code=204)
def delete_booking(booking_id: str):

    if booking_id not in bookings:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    del bookings[booking_id]
    return None