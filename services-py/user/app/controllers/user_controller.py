"""Controller: nhận dữ liệu từ Router, gọi Service, dựng envelope + mã HTTP. Không viết SQL."""
import re

from fastapi import Request

from app.core import config
from app.core.http import EnvelopeResponse, error, success
from app.core.jwt_auth import JwtAuthError, is_internal_request, verify_authorization_header
from app.schemas import (
    Admin2faVerifyRequest,
    CreateUserRequest,
    LoginRequest,
    LoginResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
    UpdateUserRequest,
    UserResponse,
)
from app.services import (
    AdminLoginForbiddenError,
    InvalidCredentialsError,
    LastAdminError,
    UsernameTakenError,
    UserNotFoundError,
    UserService,
)
from app.services.admin_2fa import (
    Admin2faError,
    start_challenge,
    start_password_reset,
    verify_challenge,
    verify_password_reset,
)

_ID_RE = re.compile(r"[+-]?[0-9]+")  # chỉ chữ số ASCII
_INT32_MAX = 2_147_483_647  # id cũ là INT (Java Integer.parseInt)


class UserController:
    def __init__(self, service: UserService):
        self._service = service

    def health_ready(self) -> EnvelopeResponse:
        self._service.ping()
        return success(200, {"service": config.SERVICE_NAME, "ready": True, "db": "ok"})

    def register(self, body: RegisterRequest) -> EnvelopeResponse:
        try:
            user = self._service.register(body.username, body.password, body.email)
        except UsernameTakenError:
            return error(409, "Tên đăng nhập đã tồn tại", code="CONFLICT")
        return success(201, UserResponse.from_entity(user).model_dump(by_alias=True))

    def login(self, body: LoginRequest) -> EnvelopeResponse:
        try:
            user, token = self._service.login(body.username, body.password)
        except InvalidCredentialsError:
            return error(401, "Sai tên đăng nhập hoặc mật khẩu", code="UNAUTHORIZED")
        except AdminLoginForbiddenError:
            return error(403, "Tài khoản quản trị vui lòng đăng nhập bằng xác thực OTP tại trang Quản trị", code="FORBIDDEN")
        data = LoginResponse(id=user.id, username=user.username, role=user.role, token=token)
        return success(200, data.model_dump(by_alias=True))

    def password_reset_request(self, body: PasswordResetRequest) -> EnvelopeResponse:
        try:
            account = self._service.find_account_for_reset(body.username)
            challenge = start_password_reset(account)
        except InvalidCredentialsError:
            return error(404, "Không tìm thấy tài khoản phù hợp", code="NOT_FOUND")
        except Admin2faError as exc:
            return error(exc.status_code, exc.message, code=exc.code)
        return success(200, challenge)

    def password_reset_confirm(self, body: PasswordResetConfirmRequest) -> EnvelopeResponse:
        try:
            username = verify_password_reset(body.challenge_id, body.otp)
            self._service.reset_password_by_username(username, body.new_password)
        except Admin2faError as exc:
            return error(exc.status_code, exc.message, code=exc.code)
        except InvalidCredentialsError:
            return error(404, "Tài khoản không tồn tại", code="NOT_FOUND")
        return success(200, {"message": "Đổi mật khẩu thành công. Bạn có thể đăng nhập bằng mật khẩu mới."})

    def admin_login(self, body: LoginRequest) -> EnvelopeResponse:
        try:
            account = self._service.verify_credentials(body.username, body.password)
            challenge = start_challenge(account)
        except InvalidCredentialsError:
            return error(401, "Sai tên đăng nhập hoặc mật khẩu", code="UNAUTHORIZED")
        except Admin2faError as exc:
            return error(exc.status_code, exc.message, code=exc.code)
        return success(200, challenge)

    def admin_login_verify(self, body: Admin2faVerifyRequest) -> EnvelopeResponse:
        try:
            username = verify_challenge(body.challenge_id, body.otp)
            user, token = self._service.issue_token_for_username(username)
        except Admin2faError as exc:
            return error(exc.status_code, exc.message, code=exc.code)
        except InvalidCredentialsError:
            return error(401, "Tài khoản không hợp lệ", code="UNAUTHORIZED")
        data = LoginResponse(id=user.id, username=user.username, role=user.role, token=token)
        return success(200, data.model_dump(by_alias=True))

    def password_reset_request(self, body: PasswordResetRequest) -> EnvelopeResponse:
        try:
            account = self._service.find_account_for_reset(body.username)
            challenge = start_password_reset(account)
        except InvalidCredentialsError:
            return error(404, "Không tìm thấy tài khoản phù hợp", code="NOT_FOUND")
        except Admin2faError as exc:
            return error(exc.status_code, exc.message, code=exc.code)
        return success(200, challenge)

    def password_reset_confirm(self, body: PasswordResetConfirmRequest) -> EnvelopeResponse:
        try:
            username = verify_password_reset(body.challenge_id, body.otp)
            self._service.reset_password_by_username(username, body.new_password)
        except Admin2faError as exc:
            return error(exc.status_code, exc.message, code=exc.code)
        except InvalidCredentialsError:
            return error(404, "Tài khoản không tồn tại", code="NOT_FOUND")
        return success(200, {"message": "Đổi mật khẩu thành công. Bạn có thể đăng nhập bằng mật khẩu mới."})

    def list_users(self, username: str | None, request: Request | None = None) -> EnvelopeResponse:
        q_name = username.strip() if username is not None else None
        if config.JWT_REQUIRED and request is not None and not is_internal_request(request.headers.get("x-internal-key")):
            try:
                claims = verify_authorization_header(request.headers.get("authorization"))
            except JwtAuthError as exc:
                return error(exc.status_code, exc.message, code=exc.code)
            if claims.get("role") != "ADMIN":
                if not q_name or q_name.casefold() != str(claims.get("sub", "")).casefold():
                    return error(403, "Không đủ quyền xem danh sách người dùng", code="FORBIDDEN")
        users = self._service.list_users(q_name)
        return success(200, [UserResponse.from_entity(u).model_dump(by_alias=True) for u in users])

    def get_user(self, raw_id: str, request: Request | None = None) -> EnvelopeResponse:
        user_id, bad = _parse_id(raw_id)
        if bad:
            return bad
        if config.JWT_REQUIRED and request is not None and not is_internal_request(request.headers.get("x-internal-key")):
            try:
                claims = verify_authorization_header(request.headers.get("authorization"))
            except JwtAuthError as exc:
                return error(exc.status_code, exc.message, code=exc.code)
            if claims.get("role") != "ADMIN" and int(claims.get("userId", -1)) != user_id:
                return error(403, "Không đủ quyền xem thông tin người dùng khác", code="FORBIDDEN")
        try:
            user = self._service.get_user(user_id)
        except UserNotFoundError:
            return _not_found(user_id)
        return success(200, UserResponse.from_entity(user).model_dump(by_alias=True))

    def create_user(self, body: CreateUserRequest, request: Request | None = None) -> EnvelopeResponse:
        role = body.role
        if config.JWT_REQUIRED and request is not None:
            auth_hdr = request.headers.get("authorization")
            if role == "ADMIN":
                try:
                    verify_authorization_header(auth_hdr, required_role="ADMIN")
                except JwtAuthError as exc:
                    return error(exc.status_code, exc.message, code=exc.code)
            else:
                role = "USER"
        try:
            user = self._service.create_user(body.username, body.password, body.email, role)
        except UsernameTakenError:
            return error(409, "Tên đăng nhập đã tồn tại", code="CONFLICT")
        return success(201, UserResponse.from_entity(user).model_dump(by_alias=True))

    def update_user(self, raw_id: str, body: UpdateUserRequest, request: Request | None = None) -> EnvelopeResponse:
        user_id, bad = _parse_id(raw_id)
        if bad:
            return bad
        changes = body.changes()
        if config.JWT_REQUIRED and request is not None:
            try:
                claims = verify_authorization_header(request.headers.get("authorization"))
            except JwtAuthError as exc:
                return error(exc.status_code, exc.message, code=exc.code)
            if claims.get("role") != "ADMIN":
                if int(claims.get("userId", -1)) != user_id:
                    return error(403, "Không đủ quyền chỉnh sửa người dùng khác", code="FORBIDDEN")
                if "role" in changes and changes["role"] != "USER":
                    return error(403, "Không được phép tự nâng quyền lên ADMIN", code="FORBIDDEN")
        try:
            user = self._service.update_user(user_id, changes)
        except UserNotFoundError:
            return _not_found(user_id)
        except UsernameTakenError:
            return error(409, "Tên đăng nhập đã tồn tại", code="CONFLICT")
        except LastAdminError:
            return error(409, "Không thể hạ quyền quản trị viên cuối cùng", code="CONFLICT")
        return success(200, UserResponse.from_entity(user).model_dump(by_alias=True))

    def delete_user(self, raw_id: str, request: Request | None = None) -> EnvelopeResponse:
        user_id, bad = _parse_id(raw_id)
        if bad:
            return bad
        if config.JWT_REQUIRED and request is not None:
            try:
                claims = verify_authorization_header(request.headers.get("authorization"))
            except JwtAuthError as exc:
                return error(exc.status_code, exc.message, code=exc.code)
            if claims.get("role") != "ADMIN" and int(claims.get("userId", -1)) != user_id:
                return error(403, "Không đủ quyền xóa người dùng khác", code="FORBIDDEN")
        try:
            self._service.delete_user(user_id)
        except UserNotFoundError:
            return _not_found(user_id)
        except LastAdminError:
            return error(409, "Không thể xóa quản trị viên cuối cùng", code="CONFLICT")
        return success(200, {"id": user_id, "deleted": True})


def _parse_id(raw_id: str) -> tuple[int, EnvelopeResponse | None]:
    if not _ID_RE.fullmatch(raw_id):
        return 0, error(400, "id phải là số nguyên", code="VALIDATION_ERROR")
    user_id = int(raw_id)
    if user_id <= 0 or user_id > _INT32_MAX:
        return 0, error(400, "id phải là số nguyên dương", code="VALIDATION_ERROR")
    return user_id, None


def _not_found(user_id: int) -> EnvelopeResponse:
    return error(404, f"Không tìm thấy người dùng có id {user_id}", code="NOT_FOUND")
