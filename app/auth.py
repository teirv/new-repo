import bcrypt
from fastapi import Request

from .db import SessionLocal, User


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


class LoginRequired(Exception):
    pass


def current_user(request: Request) -> User:
    uid = request.session.get("uid")
    if uid:
        with SessionLocal() as s:
            user = s.get(User, uid)
            if user:
                return user
    request.session.clear()
    raise LoginRequired()
