"""HTTP routes for the Showtime API."""
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from app import controllers
from app.core import config
from app.core.jwt_auth import is_internal_request, verify_authorization_header

api_router = APIRouter()


def require_admin(request: Request) -> None:
    if not config.JWT_REQUIRED:
        return
    if is_internal_request(request.headers.get("x-internal-key")):
        return
    verify_authorization_header(request.headers.get("authorization"), required_role="ADMIN")


@api_router.get("/health")
def health():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "port": config.PORT}}


@api_router.get("/health/live", include_in_schema=False)
def health_live():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "live": True}}


@api_router.get("/health/ready", include_in_schema=False)
def health_ready():
    from app.db.connection import get_connection
    with get_connection() as conn:
        conn.execute("SELECT 1").fetchone()
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "ready": True, "db": "ok"}}


@api_router.get("/api/showtimes")
async def list_showtimes(
    movie_id_camel: str | None = Query(default=None, alias="movieId"),
    movie_id_snake: str | None = Query(default=None, alias="movie_id"),
    upcoming: str | None = None,
):
    return await controllers.list_showtimes(
        movie_id_camel, movie_id_snake, upcoming
    )


@api_router.get("/api/showtimes/{showtime_id}")
def get_showtime(showtime_id: int):
    return controllers.get_showtime(showtime_id)


@api_router.post("/api/showtimes", status_code=201)
async def create_showtime(request: Request, _admin: None = Depends(require_admin)):
    return await controllers.create_showtime(request)


@api_router.put("/api/showtimes/{showtime_id}")
async def update_showtime(showtime_id: int, request: Request, _admin: None = Depends(require_admin)):
    return await controllers.update_showtime(showtime_id, request)


@api_router.delete("/api/showtimes/{showtime_id}")
def delete_showtime(showtime_id: int, _admin: None = Depends(require_admin)):
    return controllers.delete_showtime(showtime_id)


@api_router.options("/health")
@api_router.options("/api/showtimes")
def options_collection() -> Response:
    return Response(status_code=204)


@api_router.options("/api/showtimes/{showtime_id}")
def options_showtime(showtime_id: int) -> Response:
    _ = showtime_id
    return Response(status_code=204)
