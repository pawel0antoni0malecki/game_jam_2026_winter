"""Profil gracza (3.1, 3.2, 3.22)."""

import random
import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.sqlmodule import config
from app.sqlmodule.characters import refill_recruitment
from app.sqlmodule.exceptions import AlreadyExistsError, NotFoundError
from app.sqlmodule.helpers import USER_TABLE, get_player, transactional, validate_nick
from app.sqlmodule.models import Player, PlayerStats


def validate_avatar(avatar: int) -> int:
    if (
        not isinstance(avatar, int)
        or isinstance(avatar, bool)
        or not config.AVATAR_MIN <= avatar <= config.AVATAR_MAX
    ):
        raise ValueError(
            f"Avatar musi być liczbą od {config.AVATAR_MIN} do {config.AVATAR_MAX}"
        )
    return avatar


def get_player_by_user_id(session: Session, user_id: uuid.UUID) -> Player | None:
    """Profil gracza zalogowanego użytkownika albo None (3.1)."""
    return session.exec(select(Player).where(Player.user_id == user_id)).first()


@transactional
def create_player_profile(
    session: Session,
    user_id: uuid.UUID,
    nick: str,
    avatar: int,
    rng: random.Random | None = None,
) -> Player:
    """Tworzy profil gry, statystyki i pierwszą listę rekrutacji (3.2)."""
    validate_avatar(avatar)
    nick = validate_nick(nick)
    user = session.execute(
        select(USER_TABLE.c.id).where(USER_TABLE.c.id == user_id)
    ).first()
    if user is None:
        raise NotFoundError(f"Nie ma użytkownika {user_id}")
    if get_player_by_user_id(session, user_id) is not None:
        raise AlreadyExistsError("Ten użytkownik ma już profil gracza")
    player = Player(user_id=user_id, nick=nick, avatar=avatar, gold=config.START_GOLD)
    session.add(player)
    try:
        session.flush()  # UNIQUE(user_id) chroni przed podwójnym kliknięciem
    except IntegrityError:
        raise AlreadyExistsError("Ten użytkownik ma już profil gracza") from None
    assert player.id is not None
    session.add(PlayerStats(player_id=player.id))
    refill_recruitment(session, player, rng)
    return player


@transactional
def change_nick(session: Session, player_id: int, nick: str) -> Player:
    """Zmienia nick (obcięcie spacji, niepusty, do 32 znaków; nie musi być unikalny)."""
    player = get_player(session, player_id)
    player.nick = validate_nick(nick)
    return player
