"""Service: nghiệp vụ đăng ký / đăng nhập / tra cứu người dùng.

Không viết SQL, không biết HTTP. Chỉ gọi xuống Repository.
"""
import time

import bcrypt
import jwt

from app.core import config

from app.entities import User, UserAccount
from app.repositories import DuplicateUsernameError, UserRepository
from app.services.errors import AdminLoginForbiddenError, InvalidCredentialsError, LastAdminError, UsernameTakenError, UserNotFoundError

BCRYPT_ROUNDS = 10  # cost 10, tiền tố $2a$ - khớp hash trong seed cũ
DEMO_TOKEN_PREFIX = "demo-token-"  # khi chưa cấu hình JWT_SECRET
JWT_TTL_SECONDS = 2 * 60 * 60  # 2 giờ (kế hoạch v2.1 §5)
MIN_SECRET_BYTES = 32

_dummy_hash: bytes | None = None


def _get_dummy_hash() -> bytes:
    """Hash giả để đăng nhập tài khoản không tồn tại tốn thời gian tương đương (chống dò username)."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt(rounds=BCRYPT_ROUNDS, prefix=b"2a"))
    return _dummy_hash


def hash_password(password: str) -> str:
    """BCrypt ($2a$, cost 10). ``password`` đã được schema giới hạn <= 72 byte."""
    raw = password.encode("utf-8")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS, prefix=b"2a")).decode("ascii")


def verify_password(password: str, password_hash: bytes | str) -> bool:
    """So khớp BCrypt; hash hỏng hoặc mật khẩu > 72 byte coi như không khớp (không ném lỗi)."""
    hashed = password_hash.encode("utf-8") if isinstance(password_hash, str) else password_hash
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed)
    except ValueError:
        return False


class UserService:
    def __init__(self, repository: UserRepository):
        self._repo = repository

    def ping(self) -> None:
        self._repo.ping()

    def register(self, username: str, password: str, email: str | None) -> User:
        """Đăng ký tài khoản mới. Role luôn là USER (không nhận role từ client)."""
        if self._repo.find_by_username(username) is not None:
            raise UsernameTakenError(username)
        password_hash = hash_password(password)
        try:
            return self._repo.insert(username, password_hash, email)
        except DuplicateUsernameError as exc:  # hai yêu cầu đồng thời cùng username
            raise UsernameTakenError(username) from exc

    def login(self, username: str, password: str) -> tuple[User, str]:
        """Kiểm tra BCrypt. Trả về (user công khai, token). Sai user và sai mật khẩu: CÙNG một lỗi."""
        account: UserAccount | None = self._repo.find_account_by_username(username)
        if account is None:
            verify_password(password, _get_dummy_hash())  # cân bằng thời gian xử lý
            raise InvalidCredentialsError()
        if not verify_password(password, account.password_hash):
            raise InvalidCredentialsError()
        if account.role == "ADMIN":
            raise AdminLoginForbiddenError()
        return account.to_user(), self._issue_token(account)

    def verify_credentials(self, username: str, password: str) -> UserAccount:
        """Kiểm tra BCrypt và trả về UserAccount đầy đủ (gồm email, role) cho luồng 2FA."""
        account: UserAccount | None = self._repo.find_account_by_username(username)
        if account is None:
            verify_password(password, _get_dummy_hash())
            raise InvalidCredentialsError()
        if not verify_password(password, account.password_hash):
            raise InvalidCredentialsError()
        return account

    def issue_token_for_username(self, username: str) -> tuple[User, str]:
        """Phát hành JWT sau khi hoàn tất xác thực 2FA."""
        account: UserAccount | None = self._repo.find_account_by_username(username)
        if account is None:
            raise InvalidCredentialsError()
        return account.to_user(), self._issue_token(account)

    def list_users(self, username: str | None = None) -> list[User]:
        """Danh sách người dùng; có ``username`` thì trả mảng 0 hoặc 1 phần tử."""
        if username is None:
            return self._repo.find_all()
        user = self._repo.find_by_username(username)
        return [user] if user else []

    def get_user(self, user_id: int) -> User:
        user = self._repo.find_by_id(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        return user

    def create_user(self, username: str, password: str, email: str | None, role: str) -> User:
        """Admin tạo người dùng với vai trò tùy chọn (USER/ADMIN)."""
        if self._repo.find_by_username(username) is not None:
            raise UsernameTakenError(username)
        try:
            return self._repo.insert(username, hash_password(password), email, role)
        except DuplicateUsernameError as exc:
            raise UsernameTakenError(username) from exc

    def update_user(self, user_id: int, changes: dict) -> User:
        """Sửa một phần. ``changes`` có thể gồm username, password, email, role."""
        current = self.get_user(user_id)
        fields = dict(changes)
        new_name = fields.get("username")
        if new_name is not None:
            other = self._repo.find_by_username(new_name)
            if other is not None and other.id != user_id:
                raise UsernameTakenError(new_name)
        if fields.get("role") == "USER" and current.role == "ADMIN" and self._repo.count_admins() <= 1:
            raise LastAdminError()
        if "password" in fields:
            fields["password_hash"] = hash_password(fields.pop("password"))
        try:
            user = self._repo.update(user_id, fields)
        except DuplicateUsernameError as exc:
            raise UsernameTakenError(str(new_name)) from exc
        if user is None:
            raise UserNotFoundError(user_id)
        return user

    def delete_user(self, user_id: int) -> None:
        """Xóa người dùng; không cho xóa quản trị viên cuối cùng."""
        current = self.get_user(user_id)
        if current.role == "ADMIN" and self._repo.count_admins() <= 1:
            raise LastAdminError()
        if not self._repo.delete(user_id):
            raise UserNotFoundError(user_id)

    def find_account_for_reset(self, username: str) -> UserAccount:
        account = self._repo.find_account_by_username(username)
        if account is None:
            raise InvalidCredentialsError()
        return account

    def reset_password_by_username(self, username: str, new_password: str) -> User:
        account = self._repo.find_account_by_username(username)
        if account is None:
            raise InvalidCredentialsError()
        updated = self._repo.update(account.id, {"password_hash": hash_password(new_password)})
        if updated is None:
            raise InvalidCredentialsError()
        return updated

    @staticmethod
    def _issue_token(account: UserAccount) -> str:
        """JWT HS256 (sub, userId, role, iat, exp +2 giờ) khi JWT_SECRET >= 32 byte; production fail-closed."""
        secret = config.JWT_SECRET
        if len(secret.encode("utf-8")) < MIN_SECRET_BYTES:
            if getattr(config, "APP_ENV", "development") == "production":
                raise RuntimeError("APP_ENV=production không cho phép dùng demo-token")
            return f"{DEMO_TOKEN_PREFIX}{account.username}"
        now = int(time.time())
        claims = {"sub": account.username, "userId": account.id, "role": account.role, "iat": now, "exp": now + JWT_TTL_SECONDS}
        return jwt.encode(claims, secret, algorithm="HS256")
