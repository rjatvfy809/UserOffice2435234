"""Хеширование паролей (bcrypt)."""

import bcrypt

# bcrypt учитывает только первые 72 байта: более длинные пароли отклоняются, а не обрезаются.
MAX_PASSWORD_BYTES = 72


def password_too_long(password: str) -> bool:
    return len(password.encode()) > MAX_PASSWORD_BYTES


def hash_password(password: str) -> str:
    if password_too_long(password):
        raise ValueError(f"Пароль длиннее {MAX_PASSWORD_BYTES} байт в UTF-8")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    if password_too_long(password):
        return False
    return bcrypt.checkpw(password.encode(), password_hash.encode("ascii"))
