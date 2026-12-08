"""Business rules for Showtime; no HTTP request or SQL access belongs here."""

import logging
import re
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.core import config
from app.core.request_id import request_id_var
from app.entities import Showtime
from app.repositories import (
    UNKNOWN_MOVIE_DURATION_MINUTES,
    ShowtimeConflictError,
    create_showtime,
    delete_showtime,
    get_scheduled_days,
    get_showtime,
    list_showtimes,
    schedule_transaction,
    update_showtime,
)

logger = logging.getLogger("showtime-service")

_CINEMAS = (
    "CGV Vincom Đồng Khởi",
    "Lotte Cinema Cantavil",
    "BHD Star Bitexco",
)
_SCHEDULE_SLOTS = ("09:30", "12:15", "15:00", "17:45", "20:30", "22:45")


class ShowtimeServiceError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _not_found(showtime_id: int) -> ShowtimeServiceError:
    return ShowtimeServiceError(
        404, "NOT_FOUND", f"Không tìm thấy suất chiếu với ID = {showtime_id}"
    )


_REAL_ASYNC_CLIENT = httpx.AsyncClient
_shared_http_client: httpx.AsyncClient | None = None


def _get_shared_client() -> httpx.AsyncClient:
    global _shared_http_client
    if _shared_http_client is None or _shared_http_client.is_closed:
        _shared_http_client = httpx.AsyncClient(
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=15.0),
            trust_env=False,
        )
    return _shared_http_client


async def close_http_client() -> None:
    global _shared_http_client
    if _shared_http_client is not None and not _shared_http_client.is_closed:
        await _shared_http_client.aclose()
    _shared_http_client = None


def _trace_headers() -> dict[str, str]:
    rid = request_id_var.get()
    return {"X-Request-ID": rid} if rid and rid != "-" else {}


async def _assert_movie_exists(movie_id: int) -> None:
    if not config.VALIDATE_MOVIE:
        return
    url = f"{config.MOVIE_SERVICE_URL.rstrip('/')}/api/movies/{movie_id}"
    try:
        if httpx.AsyncClient is not _REAL_ASYNC_CLIENT:
            async with httpx.AsyncClient(timeout=config.UPSTREAM_TIMEOUT_SECONDS) as client:
                response = await client.get(url, headers=_trace_headers())
        else:
            response = await _get_shared_client().get(
                url, headers=_trace_headers(), timeout=config.UPSTREAM_TIMEOUT_SECONDS
            )
    except httpx.RequestError as exc:
        logger.warning("Không gọi được Movie Service để kiểm tra movieId: %s", exc)
        raise ShowtimeServiceError(
            503,
            "MOVIE_SERVICE_UNAVAILABLE",
            "Không gọi được Movie Service để kiểm tra movieId",
        ) from exc

    if response.status_code == 404:
        raise ShowtimeServiceError(
            400,
            "MOVIE_NOT_FOUND",
            f"Không tồn tại phim có movieId = {movie_id}",
        )
    if response.status_code != 200:
        raise ShowtimeServiceError(
            502,
            "MOVIE_SERVICE_ERROR",
            "Movie Service trả lỗi khi kiểm tra movieId",
        )


async def create(data: dict[str, object]) -> Showtime:
    movie_id = int(data["movie_id"])
    await _assert_movie_exists(movie_id)
    durations = await _movie_durations_for_mutation(movie_id)
    try:
        return create_showtime(
            movie_id=movie_id,
            cinema=str(data["cinema"]),
            room=str(data["room"]),
            showtime=str(data["time"]),
            price=int(data["price"]),
            durations=durations,
        )
    except ShowtimeConflictError as error:
        raise ShowtimeServiceError(
            409, "SHOWTIME_CONFLICT", f"Phòng đã có suất chiếu ID = {error.showtime_id}"
        ) from error


async def update(showtime_id: int, changes: dict[str, object]) -> Showtime:
    current = get_showtime(showtime_id)
    if current is None:
        raise _not_found(showtime_id)
    if "movie_id" in changes:
        await _assert_movie_exists(int(changes["movie_id"]))
    durations = None
    if {"movie_id", "cinema", "room", "time"} & changes.keys():
        durations = await _movie_durations_for_mutation(
            int(changes.get("movie_id", current.movie_id))
        )
    try:
        updated = update_showtime(showtime_id, changes, durations=durations)
    except ShowtimeConflictError as error:
        raise ShowtimeServiceError(
            409, "SHOWTIME_CONFLICT", f"Phòng đã có suất chiếu ID = {error.showtime_id}"
        ) from error
    if updated is None:
        raise _not_found(showtime_id)
    return updated


def get(showtime_id: int) -> Showtime:
    showtime = get_showtime(showtime_id)
    if showtime is None:
        raise _not_found(showtime_id)
    return showtime


def remove(showtime_id: int) -> dict[str, int | bool]:
    if not delete_showtime(showtime_id):
        raise _not_found(showtime_id)
    return {"id": showtime_id, "deleted": True}


def _local_now() -> datetime:
    try:
        configured_timezone = ZoneInfo(config.APP_TIMEZONE)
    except ZoneInfoNotFoundError:
        if config.APP_TIMEZONE != "Asia/Ho_Chi_Minh":
            raise
        logger.warning(
            "Không tìm thấy timezone database; dùng UTC+07:00 cho Asia/Ho_Chi_Minh"
        )
        configured_timezone = timezone(timedelta(hours=7))
    return datetime.now(configured_timezone)


def _movies_from_response(data: object) -> list[tuple[int, int]]:
    if not isinstance(data, dict) or data.get("status") != "success":
        return []
    movies = data.get("data")
    if not isinstance(movies, list):
        return []
    durations = {
        movie["id"]: movie["duration"]
        for movie in movies
        if isinstance(movie, dict)
        and isinstance(movie.get("id"), int)
        and not isinstance(movie.get("id"), bool)
        and movie["id"] > 0
        and isinstance(movie.get("duration"), int)
        and not isinstance(movie.get("duration"), bool)
        and movie["duration"] > 0
    }
    return sorted(durations.items())


async def _schedule_movies() -> list[tuple[int, int]]:
    url = f"{config.MOVIE_SERVICE_URL.rstrip('/')}/api/movies"
    try:
        if httpx.AsyncClient is not _REAL_ASYNC_CLIENT:
            async with httpx.AsyncClient(timeout=config.UPSTREAM_TIMEOUT_SECONDS) as client:
                response = await client.get(url, headers=_trace_headers())
        else:
            response = await _get_shared_client().get(
                url, headers=_trace_headers(), timeout=config.UPSTREAM_TIMEOUT_SECONDS
            )
        if response.status_code == 200:
            movies = _movies_from_response(response.json())
            if movies:
                return movies
        else:
            logger.warning(
                "Movie Service trả HTTP %s khi lấy danh sách phim",
                response.status_code,
            )
    except (httpx.RequestError, ValueError) as exc:
        logger.warning("Không lấy được danh sách phim để xếp lịch: %s", exc)
    # Không thể xếp phòng an toàn nếu Movie Service không cung cấp thời lượng.
    return []


async def _movie_durations_for_mutation(movie_id: int) -> dict[int, int]:
    movies = await _schedule_movies()
    if not movies:
        raise ShowtimeServiceError(
            503, "MOVIE_SERVICE_UNAVAILABLE", "Không lấy được thời lượng phim từ Movie Service"
        )
    durations = dict(movies)
    if movie_id not in durations:
        raise ShowtimeServiceError(
            400, "MOVIE_NOT_FOUND", f"Không tồn tại phim có movieId = {movie_id}"
        )
    return durations


def _schedule_rows(
    day: datetime, movies: list[tuple[int, int]],
    occupied: list[tuple[str, str, datetime, datetime]] | None = None,
) -> list[tuple[int, str, str, str, int]]:
    rows: list[tuple[int, str, str, str, int]] = []
    weekend = day.weekday() >= 5
    for cinema_index, cinema in enumerate(_CINEMAS):
        candidates: list[tuple[datetime, int, int, int]] = []
        for movie_index, (movie_id, duration) in enumerate(movies):
            slot_indexes = (
                (movie_index + cinema_index) % len(_SCHEDULE_SLOTS),
                (movie_index + cinema_index + 3) % len(_SCHEDULE_SLOTS),
            )
            for slot_index in slot_indexes:
                slot = _SCHEDULE_SLOTS[slot_index]
                hour, minute = map(int, slot.split(":"))
                showtime = datetime.combine(day.date(), time(hour, minute))
                candidates.append((showtime, movie_index, movie_id, duration))
        room_available = [datetime.combine(day.date(), time.min)] * 8
        for showtime, _, movie_id, duration in sorted(candidates):
            ends_at = showtime + timedelta(minutes=duration)
            room_index = next(
                (
                    index for index, available in enumerate(room_available)
                    if available <= showtime
                    and not any(
                        other_cinema == cinema and other_room == f"P{index + 1}"
                        and other_start < ends_at and showtime < other_end
                        for other_cinema, other_room, other_start, other_end in (occupied or ())
                    )
                ),
                None,
            )
            if room_index is None:
                logger.warning("Không còn phòng trống tại %s lúc %s", cinema, showtime)
                continue
            hour = showtime.hour
            price = 75_000
            if hour < 12:
                price -= 10_000
            if hour >= 17:
                price += 10_000
            if weekend:
                price += 15_000
            rows.append(
                (
                    movie_id,
                    cinema,
                    f"P{room_index + 1}",
                    showtime.strftime("%Y-%m-%d %H:%M:%S"),
                    price,
                )
            )
            room_available[room_index] = ends_at
    return rows


async def ensure_schedule() -> None:
    if config.AUTO_SCHEDULE_DAYS <= 0:
        return

    now = _local_now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=config.AUTO_SCHEDULE_DAYS)
    scheduled_days = get_scheduled_days(start, end)
    missing_days = [
        start + timedelta(days=offset)
        for offset in range(config.AUTO_SCHEDULE_DAYS)
        if (start + timedelta(days=offset)).strftime("%Y-%m-%d")
        not in scheduled_days
    ]
    if not missing_days:
        return

    movies = await _schedule_movies()
    if not movies:
        return
    durations = dict(movies)
    with schedule_transaction() as transaction:
        scheduled_days = transaction.get_scheduled_days(start, end)
        occupied = []
        for existing in transaction.list_showtimes():
            begins_at = datetime.fromisoformat(existing.time)
            minutes = durations.get(existing.movie_id, UNKNOWN_MOVIE_DURATION_MINUTES)
            occupied.append((
                existing.cinema, existing.room, begins_at,
                begins_at + timedelta(minutes=minutes),
            ))
        rows = []
        for day in missing_days:
            if day.strftime("%Y-%m-%d") in scheduled_days:
                continue
            day_rows = _schedule_rows(day, movies, occupied)
            rows.extend(day_rows)
            for movie_id, cinema, room, showtime, _ in day_rows:
                begins_at = datetime.fromisoformat(showtime)
                occupied.append((
                    cinema, room, begins_at,
                    begins_at + timedelta(minutes=durations[movie_id]),
                ))
        transaction.insert_showtimes(rows)


async def list_all(
    movie_id: int | None = None, upcoming: bool = False
) -> list[Showtime]:
    await ensure_schedule()
    upcoming_after = _local_now().strftime("%Y-%m-%d %H:%M:%S") if upcoming else None
    return list_showtimes(movie_id=movie_id, upcoming_after=upcoming_after)


def parse_movie_filter(value: str | None) -> int | None:
    if value is None:
        return None
    if re.fullmatch(r"-?\d+", value) is None or int(value) <= 0:
        raise ShowtimeServiceError(
            400, "VALIDATION_ERROR", "movieId phải là số nguyên dương"
        )
    return int(value)


def parse_upcoming(value: str | None) -> bool:
    return value is not None and value.lower() in {"1", "true"}
