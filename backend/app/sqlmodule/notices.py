"""Powiadomienia dla gracza (np. nowi bohaterowie po śmierci drużyny)."""

from sqlmodel import Session, col, select

from app.sqlmodule.exceptions import NotFoundError
from app.sqlmodule.helpers import get_player, transactional
from app.sqlmodule.models import PlayerNotice


def get_notices(session: Session, player_id: int) -> list[PlayerNotice]:
    """Niezamknięte powiadomienia gracza, od najstarszego."""
    get_player(session, player_id)
    return list(
        session.exec(
            select(PlayerNotice)
            .where(PlayerNotice.player_id == player_id)
            .order_by(col(PlayerNotice.id))
        ).all()
    )


@transactional
def dismiss_notice(session: Session, player_id: int, notice_id: int) -> None:
    """Gracz zamknął powiadomienie: znika na dobre."""
    get_player(session, player_id)
    notice = session.get(PlayerNotice, notice_id)
    if notice is None or notice.player_id != player_id:
        raise NotFoundError(f"Nie ma powiadomienia {notice_id}")
    session.delete(notice)
