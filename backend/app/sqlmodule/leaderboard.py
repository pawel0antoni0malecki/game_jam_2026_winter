"""Statystyki gracza i ranking (NOWE)."""

from typing import Any

from sqlmodel import Session, col, func, select

from app.sqlmodule import config
from app.sqlmodule import helpers as h
from app.sqlmodule.exceptions import GameValidationError
from app.sqlmodule.models import Player, PlayerStats
from app.sqlmodule.results import LeaderboardEntry

ORDER_FIELDS = (
    "best_expedition_level",
    "expeditions_won",
    "total_gold_earned",
    "characters_lost",
    "level",
)


def get_player_stats(session: Session, player_id: int) -> PlayerStats:
    """Statystyki gracza (zera, gdy wiersza jeszcze nie ma)."""
    h.get_player(session, player_id)
    stats = session.get(PlayerStats, player_id)
    return stats if stats is not None else PlayerStats(player_id=player_id)


def get_leaderboard(
    session: Session,
    limit: int = config.LEADERBOARD_DEFAULT_LIMIT,
    order_by: str = "best_expedition_level",
) -> list[LeaderboardEntry]:
    """Ranking: malejąco po order_by, remis: wyższy poziom gracza, potem niższe id."""
    if order_by not in ORDER_FIELDS:
        raise GameValidationError(
            f"order_by musi być jednym z: {', '.join(ORDER_FIELDS)}"
        )
    if not 1 <= limit <= config.ADMIN_LIST_MAX_LIMIT:
        raise GameValidationError(
            f"limit musi być od 1 do {config.ADMIN_LIST_MAX_LIMIT}"
        )
    key: Any
    if order_by == "level":
        key = col(Player.level)
    else:
        key = func.coalesce(getattr(PlayerStats, order_by), 0)
    statement = (
        select(Player, PlayerStats)
        .outerjoin(PlayerStats, col(PlayerStats.player_id) == Player.id)
        .order_by(key.desc(), col(Player.level).desc(), col(Player.id))
        .limit(limit)
    )
    return [
        LeaderboardEntry(
            player_id=player.id or 0,
            nick=player.nick,
            avatar=player.avatar,
            level=player.level,
            stats=stats if stats is not None else PlayerStats(player_id=player.id or 0),
        )
        for player, stats in session.exec(statement).all()
    ]
