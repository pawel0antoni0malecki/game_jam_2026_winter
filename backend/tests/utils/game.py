"""Pomocnicze funkcje testów gry."""

from sqlmodel import Session, select

from app.sqlmodule.models import Character, CharacterListEntry


def without_start_characters(session: Session, player_id: int) -> None:
    """Usuwa bohaterów startowych (Mag i Tank w drużynie) nowego gracza.

    Większość testów list i limitów liczy od pustej drużyny; bohaterów
    startowych sprawdzają osobne testy (test_start_characters.py).
    """
    start = session.exec(
        select(Character)
        .join(CharacterListEntry)
        .where(
            Character.player_id == player_id,
            CharacterListEntry.list_type == "active",
        )
    ).all()
    for character in start:
        session.delete(character)
    session.commit()
