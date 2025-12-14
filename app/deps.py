from fastapi import Request
from sqlalchemy.orm import Session
from .auth import COOKIE_NAME, decode_token
from .models import User

def get_current_user(request: Request, db: Session) -> User | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    sub = decode_token(token)
    if not sub:
        return None
    return db.query(User).filter(User.email == sub).first()
