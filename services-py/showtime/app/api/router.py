
"""HTTP routes for the Showtime API."""
from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from app import controllers
from app.core import config
from app.schemas import (
    ShowtimeCreate,
    ShowtimeUpdate,
    ShowtimeResponse,
    DeleteShowtimeResponse,
    SuccessEnvelope,
    ErrorEnvelope,
)

api_router = APIRouter()


class ShowtimeEnvelope(SuccessEnvelope):
    data: ShowtimeResponse


class ShowtimeListEnvelope(SuccessEnvelope):
    data: list[ShowtimeResponse]


class ShowtimeDeleteEnvelope(SuccessEnvelope):
    data: DeleteShowtimeResponse


def request_body(model, example):
    schema = model.model_json_schema(by_alias=True)

    if model is ShowtimeUpdate:
        schema["minProperties"] = 1

        for field in schema["properties"].values():
            field.pop("default", None)

            if "anyOf" in field:
                field["anyOf"] = [
                    item for item in field["anyOf"]
                    if item.get("type") != "null"
                ]

    return {
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": schema,
                    "example": example,
                }
            },
        }
    }


common_errors = {
    400: {
        "model": ErrorEnvelope,
        "description": "Dữ liệu yêu cầu không hợp lệ",
    },
    "4XX": {
        "model": ErrorEnvelope,
        "description": "Lỗi yêu cầu",
    },
    500: {
        "model": ErrorEnvelope,
        "description": "Lỗi máy chủ nội bộ",
    },
}

not_found = {
    404: {
        "model": ErrorEnvelope,
        "description": "Không tìm thấy suất chiếu",
    }
}

movie_errors = {
    502: {
        "model": ErrorEnvelope,
        "description": "Movie Service trả lỗi",
    },
    503: {
        "model": ErrorEnvelope,
        "description": "Không kết nối được Movie Service",
    },
}


@api_router.get("/health", tags=["Health"])
def health():
    return {
        "status": "success",
        "data": {
            "service": config.SERVICE_NAME,
            "port": config.PORT,
        },
    }


@api_router.get(
    "/api/showtimes",
    tags=["Showtime"],
    summary="Lấy danh sách suất chiếu",
    response_model=ShowtimeListEnvelope,
    responses=common_errors,
)
async def list_showtimes(
    movie_id_camel: str | None = Query(
        default=None, alias="movieId"
    ),
    movie_id_snake: str | None = Query(
        default=None, alias="movie_id"
    ),
    upcoming: str | None = None,
):
    return await controllers.list_showtimes(
        movie_id_camel, movie_id_snake, upcoming
    )


@api_router.get(
    "/api/showtimes/{showtime_id}",
    tags=["Showtime"],
    summary="Lấy chi tiết suất chiếu",
    response_model=ShowtimeEnvelope,
    responses={**common_errors, **not_found},
)
def get_showtime(showtime_id: int):
    return controllers.get_showtime(showtime_id)


@api_router.post(
    "/api/showtimes",
    tags=["Showtime"],
    summary="Thêm suất chiếu",
    status_code=201,
    response_model=ShowtimeEnvelope,
    responses={**common_errors, **movie_errors},
    openapi_extra=request_body(
        ShowtimeCreate,
        {
            "movieId": 1,
            "cinema": "CGV Vincom Đồng Khởi",
            "room": "P1",
            "time": "2026-12-08 14:00:00",
            "price": 75000,
        },
    ),
)
async def create_showtime(request: Request):
    return await controllers.create_showtime(request)


@api_router.put(
    "/api/showtimes/{showtime_id}",
    tags=["Showtime"],
    summary="Cập nhật suất chiếu",
    response_model=ShowtimeEnvelope,
    responses={
        **common_errors,
        **not_found,
        **movie_errors,
    },
    openapi_extra=request_body(
        ShowtimeUpdate,
        {"price": 85000},
    ),
)
async def update_showtime(
    showtime_id: int, request: Request
):
    return await controllers.update_showtime(
        showtime_id, request
    )


@api_router.delete(
    "/api/showtimes/{showtime_id}",
    tags=["Showtime"],
    summary="Xóa suất chiếu",
    response_model=ShowtimeDeleteEnvelope,
    responses={**common_errors, **not_found},
)
def delete_showtime(showtime_id: int):
    return controllers.delete_showtime(showtime_id)


@api_router.options(
    "/health", include_in_schema=False
)
@api_router.options(
    "/api/showtimes", include_in_schema=False
)
def options_collection() -> Response:
    return Response(status_code=204)


@api_router.options(
    "/api/showtimes/{showtime_id}",
    include_in_schema=False,
)
def options_showtime(showtime_id: int) -> Response:
    _ = showtime_id
    return Response(status_code=204)
