from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy import select

from ..engine.models import MODELS


def db_session(request: Request):
    session = request.app.state.db.session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def current_user(request: Request, session=Depends(db_session)):
    user_model = MODELS["auth.user"]
    uid = request.cookies.get("erp_user")
    user = session.get(user_model, uid) if uid else None
    if user is None:
        user = session.execute(select(user_model).order_by(user_model.created_at)).scalars().first()
    request.state.user = user
    return user


def user_role(session, user):
    if user is None or not user.role_id:
        return None
    return session.get(MODELS["auth.role"], user.role_id)
