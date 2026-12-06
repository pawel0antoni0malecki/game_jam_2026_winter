"""Ustalanie gracza z tokena JWT (app/api/deps.get_current_player)."""

import uuid
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlmodel import Session

from app.api.deps import get_current_player, get_current_user
from app.core.security import create_access_token
from app.models import User
from app.sqlmodule import create_player_profile
from tests.sqlmodule.conftest import new_user


def token_for(user_id: uuid.UUID, minutes: int = 5) -> str:
    return create_access_token(user_id, timedelta(minutes=minutes))


def test_token_resolves_to_player(session: Session) -> None:
    user_id = new_user(session)
    player = create_player_profile(session, user_id, "Gracz", 1)
    user = get_current_user(session, token_for(user_id))
    assert get_current_player(session, user).id == player.id


def test_user_without_profile_gets_404(session: Session) -> None:
    user = session.get(User, new_user(session))
    with pytest.raises(HTTPException) as exc:
        get_current_player(session, user)
    assert exc.value.status_code == 404


@pytest.mark.parametrize("token", ["nie-token", token_for(uuid.uuid4(), minutes=-1)])
def test_bad_or_expired_token_rejected(session: Session, token: str) -> None:
    with pytest.raises(HTTPException) as exc:
        get_current_user(session, token)
    assert exc.value.status_code == 403
