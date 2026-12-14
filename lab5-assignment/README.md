# Exam Scheduler and Room Booking System

## 1. Project Overview
This project implements an Exam Scheduler Service integrated with a Room Booking Service using Python and FastAPI.

The system allows users to:
- View available rooms.
- Schedule exams and assign suitable rooms.
- Check existing bookings.
- Submit multiple exams using a CSV file.
- Prevent duplicate exam bookings using idempotency keys.
- Handle communication failures between services.

## 2. Technologies Used
- Python
- FastAPI
- Uvicorn
- Requests
- Pydantic
- REST API
- JSON
- CSV

## 3. Project Files
- `service.py` - Room Booking Service.
- `exam_scheduler.py` - Exam Scheduler Service.
- `exams.py` - Command-line client.
- `exams.csv` - CSV file containing exam records.
- `one_exam.json` - JSON file containing a sample exam.

## 4. Installation
Install the required Python packages:

```bash
py -m pip install fastapi uvicorn requests pydantic
```

## 5. Running the Services

### Start Room Booking Service
```bash
py -m uvicorn service:app --reload --port 8000
```

### Start Exam Scheduler Service
Open another terminal and run:

```bash
py -m uvicorn exam_scheduler:app --reload --port 8001
```

## 6. API Documentation

Room Booking Service:
http://127.0.0.1:8000/docs

Exam Scheduler Service:
http://127.0.0.1:8001/docs

## 7. Running the Client
Run the command-line client using:

```bash
py exams.py --help
```

This displays the available client commands.

## 8. Main Features
- Room management.
- Exam scheduling.
- Room availability checking.
- Idempotency support.
- Retry mechanism for service communication.
- Batch exam processing using CSV.
- JSON logging.

## 9. Conclusion
The project demonstrates how to build and integrate RESTful microservices using FastAPI, including exam scheduling, room allocation, error handling, and idempotent requests.