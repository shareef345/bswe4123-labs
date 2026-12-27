import json
import sqlite3
import time
import uuid
from pathlib import Path

DB_PATH = Path(__file__).with_name("events.db")
MAX_ATTEMPTS = 3
LEASE_SECONDS = 30


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    return connection


def initialize_database():
    with get_connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            message_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS consumer_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id TEXT NOT NULL,
            consumer TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            available_at REAL NOT NULL DEFAULT 0,
            locked_until REAL NOT NULL DEFAULT 0,
            last_error TEXT,
            UNIQUE(message_id, consumer),
            FOREIGN KEY(message_id) REFERENCES events(message_id)
        );

        CREATE TABLE IF NOT EXISTS dead_letters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id TEXT NOT NULL,
            consumer TEXT NOT NULL,
            payload TEXT NOT NULL,
            attempts INTEGER NOT NULL,
            error TEXT,
            failed_at REAL NOT NULL,
            UNIQUE(message_id, consumer)
        );

        CREATE TABLE IF NOT EXISTS handled_messages (
            message_id TEXT NOT NULL,
            consumer TEXT NOT NULL,
            handled_at REAL NOT NULL,
            PRIMARY KEY(message_id, consumer)
        );

        CREATE INDEX IF NOT EXISTS queue_ready_index
        ON consumer_queue(consumer, status, available_at);
        """)


def publish_event(payload):
    initialize_database()

    message_id = str(uuid.uuid4())
    event_type = "exam.scheduled"
    now = time.time()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO events(message_id, event_type, payload, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (message_id, event_type, json.dumps(payload), now)
        )

        for consumer in ("notifier", "timetable"):
            conn.execute(
                """
                INSERT INTO consumer_queue
                (message_id, consumer, status, available_at)
                VALUES (?, ?, 'pending', ?)
                """,
                (message_id, consumer, now)
            )

    return message_id


def claim_message(consumer):
    initialize_database()
    now = time.time()

    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute(
            """
            SELECT q.id, q.message_id, q.attempts, e.event_type, e.payload
            FROM consumer_queue q
            JOIN events e ON e.message_id = q.message_id
            WHERE q.consumer = ?
              AND (
                    (q.status = 'pending' AND q.available_at <= ?)
                    OR
                    (q.status = 'processing' AND q.locked_until <= ?)
                  )
            ORDER BY q.id
            LIMIT 1
            """,
            (consumer, now, now)
        ).fetchone()

        if row is None:
            conn.commit()
            return None

        new_attempt = row["attempts"] + 1

        conn.execute(
            """
            UPDATE consumer_queue
            SET status = 'processing',
                attempts = ?,
                locked_until = ?
            WHERE id = ?
            """,
            (new_attempt, now + LEASE_SECONDS, row["id"])
        )

        conn.commit()

        return {
            "queue_id": row["id"],
            "message_id": row["message_id"],
            "event_type": row["event_type"],
            "payload": json.loads(row["payload"]),
            "attempt": new_attempt
        }


def is_handled(message_id, consumer):
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT 1 FROM handled_messages
            WHERE message_id = ? AND consumer = ?
            """,
            (message_id, consumer)
        ).fetchone()

    return row is not None


def acknowledge_message(message, consumer):
    now = time.time()

    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        conn.execute(
            """
            INSERT OR IGNORE INTO handled_messages
            (message_id, consumer, handled_at)
            VALUES (?, ?, ?)
            """,
            (message["message_id"], consumer, now)
        )

        conn.execute(
            """
            UPDATE consumer_queue
            SET status = 'done', locked_until = 0
            WHERE id = ?
            """,
            (message["queue_id"],)
        )

        conn.commit()


def reject_message(message, consumer, error):
    now = time.time()

    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        if message["attempt"] >= MAX_ATTEMPTS:
            conn.execute(
                """
                UPDATE consumer_queue
                SET status = 'dead', locked_until = 0, last_error = ?
                WHERE id = ?
                """,
                (str(error), message["queue_id"])
            )

            conn.execute(
                """
                INSERT OR IGNORE INTO dead_letters
                (message_id, consumer, payload, attempts, error, failed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    message["message_id"],
                    consumer,
                    json.dumps(message["payload"]),
                    message["attempt"],
                    str(error),
                    now
                )
            )
        else:
            delay = 2 ** message["attempt"]

            conn.execute(
                """
                UPDATE consumer_queue
                SET status = 'pending',
                    available_at = ?,
                    locked_until = 0,
                    last_error = ?
                WHERE id = ?
                """,
                (now + delay, str(error), message["queue_id"])
            )

        conn.commit()


def get_statistics():
    initialize_database()

    with get_connection() as conn:
        queue_rows = conn.execute(
            """
            SELECT consumer, status, COUNT(*) AS total
            FROM consumer_queue
            GROUP BY consumer, status
            """
        ).fetchall()

        dlq_rows = conn.execute(
            """
            SELECT consumer, COUNT(*) AS total
            FROM dead_letters
            GROUP BY consumer
            """
        ).fetchall()

        event_count = conn.execute(
            "SELECT COUNT(*) FROM events"
        ).fetchone()[0]

        handled_rows = conn.execute(
            """
            SELECT consumer, COUNT(*) AS total
            FROM handled_messages
            GROUP BY consumer
            """
        ).fetchall()

    return {
        "events_published": event_count,
        "queue": [dict(row) for row in queue_rows],
        "dead_letters": [dict(row) for row in dlq_rows],
        "handled": [dict(row) for row in handled_rows]
    }


initialize_database()