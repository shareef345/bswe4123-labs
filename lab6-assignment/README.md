# Lab Assignment 6 - Exam Events for Everyone Who Needs Them

## Project Overview

This project extends the Exam Scheduler and Room Booking Services with an event-driven messaging system.

When an exam is successfully booked, the scheduler publishes an `exam.scheduled` event. Two independent consumers process the event:

- Notifier: Simulates sending email notifications and saves them in an outbox file.
- Timetable: Stores scheduled exams in a JSON timetable file.

## Technologies

- Python
- FastAPI
- SQLite
- Requests
- Pydantic
- JSON
- CSV

## Project Files

- `service.py`: Room Booking Service.
- `exam_scheduler.py`: Exam Scheduler and event publisher.
- `exams.py`: Command-line client.
- `messaging.py`: Persistent event store and consumer queues.
- `notifier.py`: Email notification consumer.
- `timetable.py`: Timetable consumer.
- `exams.csv`: Batch exam input.

## Installation

Install dependencies:

```bash
py -m pip install fastapi uvicorn requests pydantic
```

## Running the Services

Terminal 1 - Room Booking Service:

```bash
py -m uvicorn service:app --reload --port 8000
```

Terminal 2 - Exam Scheduler:

```bash
py -m uvicorn exam_scheduler:app --reload --port 8001
```

Terminal 3 - Notifier Consumer:

```bash
py notifier.py
```

Terminal 4 - Timetable Consumer:

```bash
py timetable.py
```

A second Notifier worker can be started in another terminal:

```bash
py notifier.py
```

## Client Commands

Show rooms:

```bash
py exams.py rooms
```

Show bookings:

```bash
py exams.py show
```

Schedule an exam:

```bash
py exams.py schedule --file one_exam.json
```

Process 30 exams:

```bash
py exams.py batch --file exams.csv
```

Show timetable:

```bash
py exams.py timetable
```

Show messaging statistics:

```bash
py exams.py stats
```

## Event Processing

The scheduler publishes a unique `message_id` for each `exam.scheduled` event.

Each consumer has its own durable queue stored in SQLite.

Temporary failures are retried with exponential backoff. After three failed attempts, the message is moved to the Dead-Letter Queue.

Consumers use `message_id` to avoid duplicate processing.

## Output Files

- `events.db`: Persistent events, queues, and dead-letter records.
- `outbox.txt`: Simulated email notifications.
- `timetable.json`: Scheduled exam timetable.
- `scheduler.log`: Scheduler logs.
- `notifier.log`: Notifier logs.
- `timetable.log`: Timetable logs.

## Conclusion

This project demonstrates event-driven communication, durable messaging, independent consumers, retry handling, dead-letter queues, and duplicate message prevention.