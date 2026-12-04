Lab 4 – Making the Exam Scheduler Observable

1. Project Overview

This project improves the Exam Scheduler and Room Booking services by adding validation, structured error responses, request tracing, JSON logging, retry handling, and performance metrics.

The system consists of two FastAPI services:

- Room Booking Service: Runs on port "8000".
- Exam Scheduler Service: Runs on port "8001".

2. Project Structure

AssignmentLab4/
│
├── service.py
├── exam_scheduler.py
├── test_metrics.py
├── metrics_results.json
└── README.md

3. How to Run the Services

Install dependencies

py -m pip install fastapi uvicorn httpx requests

Start Room Booking Service

Open a PowerShell terminal and run:

$env:ROOM_FAILURE_RATE="0.3"
$env:ROOM_SERVICE_DELAY="0"
py -m uvicorn service:app --reload --port 8000

Start Exam Scheduler Service

Open another PowerShell terminal and run:

py -m uvicorn exam_scheduler:app --reload --port 8001

Open API Documentation

- Room Booking Service: http://127.0.0.1:8000/docs
- Exam Scheduler Service: http://127.0.0.1:8001/docs

4. Validation

The Exam Scheduler validates incoming exam requests.

The validation rules include:

- Exam ID must follow the required pattern: "EXAM-001".
- Course code must follow the required pattern, such as "CS101".
- Exam end time must be after the start time.
- Number of students must be between 1 and 500.
- Exam date must not be in the past.

All validation errors are collected and returned with HTTP status code "422".

5. Request IDs and JSON Logging

Each request receives a unique "request_id".

The Exam Scheduler forwards the same request ID to the Room Booking Service using the "X-Request-ID" header.

Both services produce structured JSON logs containing request information.

Retry events are also logged with details such as:

- Request ID
- Attempt number
- Failure reason
- HTTP status code

This makes it possible to trace a request across both services.

6. HTTP Status Codes

Status Code| Expected Result| What the Exam Office Should Do
201 Created| Exam scheduled successfully and a room was booked.| Confirm the exam booking.
409 Conflict| No suitable room is available.| Choose another time or reduce the number of students.
422 Unprocessable Entity| The exam request contains invalid data.| Correct the input and submit again.
502 Bad Gateway| The Room Booking Service returned errors after all retry attempts.| Try again later or contact technical support.
503 Service Unavailable| The Room Booking Service is unreachable.| Check service availability and retry later.
504 Gateway Timeout| The Room Booking Service did not respond before the timeout.| Retry the request later.

7. Failure Rate and Retry Testing

The Room Booking Service supports a configurable failure rate through the environment variable:

$env:ROOM_FAILURE_RATE="0.3"

A failure rate of "0.3" means that the service has a 30% probability of simulating a failure for an individual request.

The Exam Scheduler uses retry logic to handle temporary failures. It retries failed requests up to the configured maximum number of retries.

8. Performance Metrics

The test script sends 50 exam requests to the Exam Scheduler.

Run the test using:

py test_metrics.py

Test 1: Failure Rate = 0

Metric| Result
Total Requests| 50
Successful Requests| 50
Failed Requests| 0
Success Rate| 100%
P50 Response Time| 473.67 ms
P95 Response Time| 494.98 ms

Test 2: Failure Rate = 0.3

Metric| Result
Total Requests| 50
Successful Requests| 45
Failed Requests| 5
Success Rate| 90%
P50 Response Time| 904.41 ms
P95 Response Time| 4367.14 ms

Comparison

With a failure rate of 0.3, the system successfully handled 45 out of 50 requests.

The retry mechanism helped recover from temporary failures. Response times increased because some requests required additional attempts.

All five failed requests returned HTTP status code "502".

9. Successful Retry Logs

The following logs show one request that succeeded after a retry.

Exam Scheduler Log

{
  "service": "exam_scheduler",
  "request_id": "9fff5d69-dcf1-45d4-9875-408de8377a67",
  "event": "retry_success",
  "attempt": 1,
  "status_code": 200
}

Room Booking Service Log

{
  "service": "room_booking",
  "request_id": "9fff5d69-dcf1-45d4-9875-408de8377a67",
  "method": "PUT",
  "path": "/bookings/EXAM-149",
  "status_code": 201,
  "duration_ms": 1.46
}

Both services used the same request ID, which confirms that the request can be traced across the services.

The Room Booking Service successfully created the booking with status code "201", and the Exam Scheduler recorded a successful retry.

10. Conclusion

This lab demonstrates how observability improves the reliability and maintainability of a microservices system.

The project includes input validation, standardized error responses, request ID propagation, structured JSON logging, retry handling, configurable failure simulation, and performance measurement.

The test results show that the system achieved a 90% success rate with a simulated failure rate of 0.3.