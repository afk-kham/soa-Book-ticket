"""T4: Kiểm thử tranh chấp ghế ở mức tải đồng thời cao (50–100 yêu cầu đặt CÙNG 1 ghế).

Chứng minh giao dịch SQLite BEGIN IMMEDIATE + WAL đảm bảo:
  - ĐÚNG 1 yêu cầu thắng (HTTP 201)
  - Tất cả N-1 yêu cầu còn lại nhận HTTP 409 SEAT_TAKEN
  - KHÔNG CÓ bất kỳ lỗi 5xx / SQLITE_BUSY / database is locked nào.

Cách chạy:
  1) In-process (nhanh, dùng SQLite WAL thật, không cần bật Docker):
     python tests/load/test_seat_race.py --concurrency 60
  2) Chạy trực tiếp vào stack thật (Gateway hoặc Booking Service):
     python tests/load/test_seat_race.py --url http://127.0.0.1:8000 --concurrency 60 --showtime-id 1 --movie-id 1 --seat E9 --token <JWT>
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import os
from pathlib import Path
import sys
import tempfile
import time

import httpx


async def run_inprocess(concurrency: int = 60, seat: str = "C5") -> tuple[Counter, float]:
    booking_dir = Path(__file__).resolve().parents[2] / "services-py" / "booking"
    sys.path.insert(0, str(booking_dir))

    from app.api.deps import get_upstream
    from app.core import config
    from app.db import init_schema
    from app.main import app
    from app.services.upstream import UpstreamClient

    class _FastStubTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/api/users":
                u = request.url.params.get("username", "user1")
                return httpx.Response(200, json={"status": "success", "data": [{"id": 2, "username": u, "email": f"{u}@x.vn", "role": "USER"}]})
            if path.startswith("/api/movies/"):
                return httpx.Response(200, json={"status": "success", "data": {"id": 1, "title": "Race Movie", "genre": "Action"}})
            if path.startswith("/api/showtimes/"):
                return httpx.Response(200, json={"status": "success", "data": {"id": 1, "movieId": 1, "cinema": "SOA Q1", "room": "P1", "time": "2030-01-01 20:00:00", "price": 90000}})
            return httpx.Response(200, json={"status": "success", "data": []})

    with tempfile.TemporaryDirectory(prefix="soa-seat-race-") as tmpdir:
        db_file = str(Path(tmpdir) / "race_bookings.db")
        old_db = config.DB_PATH
        old_jwt = config.JWT_REQUIRED
        old_otp = config.OTP_REQUIRED
        config.DB_PATH = db_file
        config.JWT_REQUIRED = False
        config.OTP_REQUIRED = False
        init_schema()

        stub_upstream = UpstreamClient(transport=_FastStubTransport())
        app.dependency_overrides[get_upstream] = lambda: stub_upstream
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                t0 = time.perf_counter()

                async def _book(idx: int) -> tuple[int, str]:
                    r = await client.post(
                        "/api/booking",
                        json={
                            "username": f"racer_{idx}",
                            "movieId": 1,
                            "showtimeId": 1,
                            "seats": [seat],
                            "payNow": False,
                        },
                    )
                    code = (r.json() or {}).get("code", "") if r.headers.get("content-type", "").startswith("application/json") else ""
                    return r.status_code, code

                results = await asyncio.gather(*[_book(i) for i in range(concurrency)])
                elapsed = time.perf_counter() - t0
                return Counter(results), elapsed
        finally:
            app.dependency_overrides.clear()
            await stub_upstream.aclose()
            config.DB_PATH = old_db
            config.JWT_REQUIRED = old_jwt
            config.OTP_REQUIRED = old_otp


async def run_live(url: str, concurrency: int, movie_id: int, showtime_id: int, seat: str, token: str | None) -> tuple[Counter, float]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx.AsyncClient(base_url=url.rstrip("/"), timeout=20.0, trust_env=False) as client:
        t0 = time.perf_counter()

        async def _book(_idx: int) -> tuple[int, str]:
            r = await client.post(
                "/api/booking",
                json={
                    "username": "user1",
                    "movieId": movie_id,
                    "showtimeId": showtime_id,
                    "seats": [seat],
                    "payNow": False,
                },
                headers=headers,
            )
            code = (r.json() or {}).get("code", "") if r.headers.get("content-type", "").startswith("application/json") else ""
            return r.status_code, code

        results = await asyncio.gather(*[_book(i) for i in range(concurrency)])
        elapsed = time.perf_counter() - t0
        return Counter(results), elapsed


def main() -> int:
    parser = argparse.ArgumentParser(description="Stress test tranh chấp ghế đồng thời (T4).")
    parser.add_argument("--concurrency", type=int, default=60, help="Số request đặt cùng 1 ghế đồng thời (mặc định 60)")
    parser.add_argument("--seat", default="C5", help="Mã ghế tranh chấp (mặc định C5)")
    parser.add_argument("--url", default="", help="URL Gateway/Booking nếu test live; bỏ trống để chạy in-process")
    parser.add_argument("--movie-id", type=int, default=1)
    parser.add_argument("--showtime-id", type=int, default=1)
    parser.add_argument("--token", default=os.environ.get("SOA_USER_TOKEN", ""))
    args = parser.parse_args()

    if args.url:
        counts, elapsed = asyncio.run(run_live(args.url, args.concurrency, args.movie_id, args.showtime_id, args.seat, args.token or None))
    else:
        counts, elapsed = asyncio.run(run_inprocess(args.concurrency, args.seat))

    won = sum(v for (st, _), v in counts.items() if st == 201)
    conflicts = sum(v for (st, code), v in counts.items() if st == 409 and code == "SEAT_TAKEN")
    errors_5xx = sum(v for (st, _), v in counts.items() if st >= 500)

    print(f"[T4 Seat Race] concurrency={args.concurrency} seat={args.seat} elapsed={elapsed:.2f}s")
    print(f"  Breakdown: {dict(counts)}")
    print(f"  201 Created: {won} | 409 SEAT_TAKEN: {conflicts} | 5xx Errors: {errors_5xx}")

    if won == 1 and conflicts == args.concurrency - 1 and errors_5xx == 0:
        print("PASS: Đúng 1 người giữ được ghế, toàn bộ còn lại nhận 409 SEAT_TAKEN, 0 lỗi 5xx.")
        return 0
    print("FAIL: Kết quả tranh chấp ghế không đạt kỳ vọng!")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
