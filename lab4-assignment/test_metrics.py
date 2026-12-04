import requests
import time
import statistics
import uuid
import json
import math

from datetime import date, timedelta


SCHEDULER_URL = "http://127.0.0.1:8001/exams"

TOTAL_REQUESTS = 50


# Results storage
results = []
response_times = []

successful = 0
failed = 0


# Send 50 exam requests
for i in range(TOTAL_REQUESTS):

    exam_id = f"EXAM-{100 + i}"

    exam_data = {
        "id": exam_id,
        "course_code": f"CS{100 + i}",
        "day": (
            date.today() + timedelta(days=i + 1)
        ).isoformat(),
        "start_hour": 10,
        "end_hour": 12,
        "students": 50
    }

    request_id = str(uuid.uuid4())

    start = time.perf_counter()

    try:
        response = requests.post(
            SCHEDULER_URL,
            json=exam_data,
            headers={
                "X-Request-ID": request_id
            },
            timeout=30
        )

        elapsed = (
            time.perf_counter() - start
        ) * 1000

        response_times.append(elapsed)

        if response.status_code == 201:
            successful += 1
            result = "SUCCESS"

        else:
            failed += 1
            result = "FAILED"

        results.append({
            "request_id": request_id,
            "exam_id": exam_id,
            "status_code": response.status_code,
            "response_time_ms": round(elapsed, 2),
            "result": result
        })

        print(
            f"{exam_id}: "
            f"Status={response.status_code}, "
            f"Time={elapsed:.2f} ms"
        )

    except requests.RequestException as error:

        elapsed = (
            time.perf_counter() - start
        ) * 1000

        response_times.append(elapsed)
        failed += 1

        results.append({
            "request_id": request_id,
            "exam_id": exam_id,
            "status_code": None,
            "response_time_ms": round(elapsed, 2),
            "result": "CONNECTION ERROR",
            "error": str(error)
        })

        print(f"{exam_id}: Connection Error")


# Calculate response time metrics
sorted_times = sorted(response_times)

if sorted_times:

    p50 = statistics.median(sorted_times)

    p95_index = math.ceil(
        0.95 * len(sorted_times)
    ) - 1

    p95 = sorted_times[p95_index]

else:
    p50 = 0
    p95 = 0


# Print summary
print("\n========== TEST RESULTS ==========")

print("Total requests:", TOTAL_REQUESTS)
print("Successful:", successful)
print("Failed:", failed)

print(
    "Success rate:",
    round(successful / TOTAL_REQUESTS * 100, 2),
    "%"
)

print(
    "P50 response time:",
    round(p50, 2),
    "ms"
)

print(
    "P95 response time:",
    round(p95, 2),
    "ms"
)


# Save results
with open("metrics_results.json", "w") as file:
    json.dump(results, file, indent=4)


print("\nResults saved to metrics_results.json")
print("===================================")