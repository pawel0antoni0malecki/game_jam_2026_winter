from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models import TokenPayload, User
from app.sqlmodule import get_player_by_user_id
from app.sqlmodule.models import Player

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)


def get_db() -> Generator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except InvalidTokenError, ValidationError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user


def get_current_player(session: SessionDep, current_user: CurrentUser) -> Player:
    """Profil gry zalogowanego użytkownika, ustalony z tokena JWT.

    Token -> użytkownik (get_current_user) -> profil gracza. player_id nigdy
    nie przychodzi od klienta, więc gracz nie może działać na cudzym profilu.
    """
    player = get_player_by_user_id(session, current_user.id)
    if player is None:
        raise HTTPException(status_code=404, detail="Player profile not found")
    return player


CurrentPlayer = Annotated[Player, Depends(get_current_player)]


def get_current_player_id(player: CurrentPlayer) -> int:
    """Samo id gracza z tokena (wygodne w endpointach wołających sqlmodule)."""
    assert player.id is not None
    return player.id


CurrentPlayerId = Annotated[int, Depends(get_current_player_id)]
