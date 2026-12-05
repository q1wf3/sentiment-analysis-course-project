"""Measure request latency for a running local evaluation instance."""

import argparse
import concurrent.futures
import csv
import io
import json
import platform
import statistics
import time
from pathlib import Path

import httpx

SAMPLES = (
    "Покупкой довольна, цвет соответствует фото.",
    "На странице указано время доставки.",
    "Ужасный сервис, больше заказывать не буду.",
    "Спасибо, теперь всё работает как надо.",
    "Встреча начинается завтра в девять.",
    "Вопрос так и не решили, очень жаль.",
)


def csv_payload():
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["text"])
    writer.writerows([[SAMPLES[index % len(SAMPLES)]] for index in range(500)])
    return buffer.getvalue().encode()


def measure(client, endpoint, arguments, count, number_of_texts):
    def request(_index):
        start = time.perf_counter()
        response = client.post(endpoint, **arguments)
        elapsed = (time.perf_counter() - start) * 1000
        response.raise_for_status()
        data = response.json()
        assert data["total"] == number_of_texts
        return elapsed, data["id"]

    request_ids = []
    latency = []
    try:
        for index in range(4):
            _, run_id = request(index)
            request_ids.append(run_id)
        started = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            for elapsed, run_id in executor.map(request, range(count)):
                latency.append(elapsed)
                request_ids.append(run_id)
        duration = time.perf_counter() - started
    finally:
        for run_id in request_ids:
            client.delete(f"/api/runs/{run_id}").raise_for_status()
    p95 = sorted(latency)[(95 * len(latency) + 99) // 100 - 1]
    return {
        "requests": count,
        "concurrency": 4,
        "texts_per_request": number_of_texts,
        "error_count": 0,
        "median_ms": round(statistics.median(latency), 2),
        "p95_ms": round(p95, 2),
        "max_ms": round(max(latency), 2),
        "texts_per_second": round(count * number_of_texts / duration, 1),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("evidence/benchmark.json"))
    args = parser.parse_args()
    with httpx.Client(base_url=args.url, timeout=30) as client:
        results = {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "single": measure(client, "/api/analyze", {"json": {"text": SAMPLES[0]}}, 60, 1),
            "batch": measure(
                client,
                "/api/analyze/csv",
                {"content": csv_payload(), "headers": {"Content-Type": "text/csv"}},
                28,
                500,
            ),
        }
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
