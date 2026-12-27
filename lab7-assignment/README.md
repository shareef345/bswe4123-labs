# Lab Assignment 7
## The Exam System in One Command

### 1. Project Description

This project implements an exam scheduling system using
Docker Compose, FastAPI, and RabbitMQ.

The system consists of:

- Room Booking Service
- Exam Scheduler Service
- RabbitMQ Message Broker
- Notifier Consumers
- Timetable Consumer

### 2. Technologies Used

- Python
- FastAPI
- Docker
- Docker Compose
- RabbitMQ
- Pika
- Requests

### 3. Project Structure

lab7-assignment/
│
├── service.py
├── exam_scheduler.py
├── messaging.py
├── notifier.py
├── timetable.py
├── exams.py
├── requirements.txt
├── Dockerfile
├── compose.yaml
├── .env
├── .dockerignore
└── README.md

### 4. Start the System

Build and start all services:

```bash
docker compose up --build -d
```

Check running containers:

```bash
docker compose ps
```

View service logs:

```bash
docker compose logs -f
```

### 5. Access the Services

Room Booking Service:

http://localhost:8000/docs

Exam Scheduler:

http://localhost:8001/docs

RabbitMQ Management:

http://localhost:15672

Default RabbitMQ credentials:

Username: guest
Password: guest

### 6. Scale Notifier Consumers

Run three notifier consumers:

```bash
docker compose up -d --scale notifier=3
```

Check the notifier containers:

```bash
docker compose ps
```

### 7. Test the System

Check the Room Booking Service:

```bash
curl http://localhost:8000/health/ready
```

Check the Exam Scheduler:

```bash
curl http://localhost:8001/health/ready
```

Submit an exam using the client:

```bash
python exams.py schedule --file one_exam.json
```

Submit multiple exams:

```bash
python exams.py batch --file exams.csv
```

View available rooms:

```bash
python exams.py rooms
```

### 8. Stop the System

Stop all services:

```bash
docker compose down
```

Stop services and remove named volumes:

```bash
docker compose down -v
```

### 9. Conclusion

Docker Compose provides a single command to build and
run the exam scheduling system.

RabbitMQ enables asynchronous communication between
the Exam Scheduler, Notifier Consumers, and Timetable
Consumer.

Multiple Notifier Consumers allow messages to be
distributed among independent consumer instances.