import os
import time
import logging

from fastapi import FastAPI, HTTPException, Response, Request
from pydantic import BaseModel, Field, model_validator

app = FastAPI(title="Campus Room Booking Service")

rooms = {}
bookings = {}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()

    response = await call_next(request)

    duration = round((time.time() - start) * 1000, 2)

    logging.info(
        "method=%s path=%s status=%s duration_ms=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration
    )

    return response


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
    def validate_hours(self):
        if self.end_hour <= self.start_hour:
            raise ValueError(
                "end_hour must be greater than start_hour"
            )
        return self


@app.get("/")
def home():
    return {
        "message": "Campus Room Booking Service is running"
    }


# Liveness health check
@app.get("/health/live")
def health_live():
    return {
        "status": "alive"
    }


# Readiness health check
@app.get("/health/ready")
def health_ready():
    return {
        "status": "ready"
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


@app.put("/rooms/{room_id}")
def update_room(room_id: str, room: Room):
    if room_id not in rooms:
        raise HTTPException(
            status_code=404,
            detail="Room not found"
        )

    if room.id != room_id:
        raise HTTPException(
            status_code=400,
            detail="Room ID cannot be changed"
        )

    rooms[room_id] = room
    return room


@app.delete("/rooms/{room_id}", status_code=204)
def delete_room(room_id: str):
    if room_id not in rooms:
        raise HTTPException(
            status_code=404,
            detail="Room not found"
        )

    if any(
        booking.room_id == room_id
        for booking in bookings.values()
    ):
        raise HTTPException(
            status_code=409,
            detail="Room has existing bookings"
        )

    del rooms[room_id]
    return Response(status_code=204)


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


@app.put("/bookings/{booking_id}")
def create_booking(booking_id: str, booking: Booking):
    if booking.id != booking_id:
        raise HTTPException(
            status_code=400,
            detail="Booking ID mismatch"
        )

    if booking.room_id not in rooms:
        raise HTTPException(
            status_code=404,
            detail="Room not found"
        )

    existing = bookings.get(booking_id)

    if existing:
        if existing == booking:
            return existing

        raise HTTPException(
            status_code=409,
            detail="Booking ID already used with different data"
        )

    for current in bookings.values():
        if (
            current.room_id == booking.room_id
            and current.date == booking.date
            and booking.start_hour < current.end_hour
            and booking.end_hour > current.start_hour
        ):
            raise HTTPException(
                status_code=409,
                detail="Room booking overlaps with an existing booking"
            )

    bookings[booking_id] = booking
    return booking


@app.delete("/bookings/{booking_id}", status_code=204)
def delete_booking(booking_id: str):
    if booking_id not in bookings:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    del bookings[booking_id]
    return Response(status_code=204)