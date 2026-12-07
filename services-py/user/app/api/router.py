"""Router của User Service: chỉ khai báo path/method/mã HTTP và nối sang Controller.

Chỉ các endpoint có trong API_CONTRACT §4 + /health (hạ tầng). /api/users có đủ CRUD (TV3 đã đồng ý).
"""
from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import get_user_controller
from app.controllers import UserController
from app.core import config
from app.schemas import (
    Admin2faVerifyRequest,
    CreateUserRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
    UpdateUserRequest,
)

api_router = APIRouter()


@api_router.get("/health", tags=["health"])
def health():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "port": config.PORT}}


@api_router.get("/health/live", include_in_schema=False)
def health_live():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "live": True}}


@api_router.get("/health/ready", include_in_schema=False)
def health_ready(controller: UserController = Depends(get_user_controller)):
    return controller.health_ready()


@api_router.post("/api/register", status_code=201, tags=["users"], summary="Đăng ký (role luôn USER)")
def register(body: RegisterRequest, controller: UserController = Depends(get_user_controller)):
    return controller.register(body)


@api_router.post("/api/login", status_code=200, tags=["users"], summary="Đăng nhập (BCrypt)")
def login(body: LoginRequest, controller: UserController = Depends(get_user_controller)):
    return controller.login(body)


@api_router.post("/api/admin/login", status_code=200, tags=["users"], summary="Đăng nhập Admin bước 1 (gửi OTP 2FA qua email)")
def admin_login(body: LoginRequest, controller: UserController = Depends(get_user_controller)):
    return controller.admin_login(body)


@api_router.post("/api/admin/login/verify", status_code=200, tags=["users"], summary="Đăng nhập Admin bước 2 (xác nhận OTP 2FA)")
def admin_login_verify(body: Admin2faVerifyRequest, controller: UserController = Depends(get_user_controller)):
    return controller.admin_login_verify(body)


@api_router.post("/api/password-reset/request", status_code=200, include_in_schema=False)
def password_reset_request(body: PasswordResetRequest, controller: UserController = Depends(get_user_controller)):
    return controller.password_reset_request(body)


@api_router.post("/api/password-reset/confirm", status_code=200, include_in_schema=False)
def password_reset_confirm(body: PasswordResetConfirmRequest, controller: UserController = Depends(get_user_controller)):
    return controller.password_reset_confirm(body)


@api_router.get("/api/users", tags=["users"], summary="Danh sách; ?username=x -> mảng 0/1 phần tử")
def list_users(
    request: Request,
    username: str | None = Query(default=None),
    controller: UserController = Depends(get_user_controller),
):
    return controller.list_users(username, request)


@api_router.get("/api/users/{user_id}", tags=["users"], summary="Chi tiết theo id")
def get_user(user_id: str, request: Request, controller: UserController = Depends(get_user_controller)):
    return controller.get_user(user_id, request)



@api_router.post("/api/users", status_code=201, tags=["users"], summary="Admin tạo người dùng (role USER/ADMIN)")
def create_user(body: CreateUserRequest, request: Request, controller: UserController = Depends(get_user_controller)):
    return controller.create_user(body, request)


@api_router.put("/api/users/{user_id}", tags=["users"], summary="Sửa người dùng (mọi trường tùy chọn)")
def update_user(
    user_id: str,
    body: UpdateUserRequest,
    request: Request,
    controller: UserController = Depends(get_user_controller),
):
    return controller.update_user(user_id, body, request)


# PATCH cùng hành vi với PUT: vẫn hoạt động nhưng ẩn khỏi Swagger cho gọn
@api_router.patch("/api/users/{user_id}", include_in_schema=False)
def patch_user(
    user_id: str,
    body: UpdateUserRequest,
    request: Request,
    controller: UserController = Depends(get_user_controller),
):
    return controller.update_user(user_id, body, request)


@api_router.delete("/api/users/{user_id}", tags=["users"], summary="Xóa người dùng (không xóa ADMIN cuối cùng)")
def delete_user(user_id: str, request: Request, controller: UserController = Depends(get_user_controller)):
    return controller.delete_user(user_id, request)
