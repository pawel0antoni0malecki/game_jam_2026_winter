"""Tworzenie postaci i lista rekrutacji (3.3, 3.4)."""

import random

from sqlmodel import Session, select

from app.sqlmodule import config, static_data
from app.sqlmodule.exceptions import AlreadyExistsError
from app.sqlmodule.helpers import (
    characters_on_list,
    delete_character_silently,
    ensure_list_capacity,
    first_free_position,
    get_player,
    get_rng,
    is_mage,
    pick_name,
    pick_skills,
    transactional,
    validate_list_type,
    validate_nick,
)
from app.sqlmodule.models import Character, CharacterListEntry, CharacterSkill, Player
from app.sqlmodule.rules import list_limit


def new_character(
    session: Session,
    player: Player,
    list_type: str,
    class_id: int | None = None,
    rng: random.Random | None = None,
    name: str | None = None,
) -> Character:
    """Tworzy losową postać na liście (bez commita). name=None: imię z puli."""
    assert player.id is not None
    validate_list_type(list_type)
    rng = get_rng(rng)
    ensure_list_capacity(session, player, list_type)
    if class_id is None:
        class_id = rng.choice(static_data.get_classes()).id
    else:
        static_data.get_class(class_id)  # NotFoundError dla nieznanej klasy
    if name is None:
        name = pick_name(session, player.id, rng)
    else:
        name = validate_nick(name)
        taken = session.exec(
            select(Character.id).where(
                Character.player_id == player.id, Character.name == name
            )
        ).first()
        if taken is not None:
            raise AlreadyExistsError(f"Gracz ma już postać o imieniu {name!r}")
    character = Character(
        player_id=player.id,
        name=name,
        class_id=class_id,
        mana=config.MAX_MANA if is_mage(class_id) else None,
    )
    session.add(character)
    session.flush()
    assert character.id is not None
    for slot, skill in enumerate(pick_skills(class_id, rng), start=1):
        session.add(
            CharacterSkill(character_id=character.id, slot=slot, skill_id=skill.id)
        )
    session.add(
        CharacterListEntry(
            character_id=character.id,
            player_id=player.id,
            list_type=list_type,
            position=first_free_position(session, player.id, list_type),
        )
    )
    session.flush()
    return character


def refill_recruitment(
    session: Session, player: Player, rng: random.Random | None = None
) -> list[Character]:
    """Kasuje kandydatów (bez cmentarza) i losuje nowych do limitu karczmy."""
    assert player.id is not None
    rng = get_rng(rng)
    for candidate in characters_on_list(session, player.id, "recruitment"):
        delete_character_silently(session, candidate)
    return [
        new_character(session, player, "recruitment", rng=rng)
        for _ in range(list_limit("recruitment", player))
    ]


@transactional
def create_character(
    session: Session,
    player_id: int,
    list_type: str = "recruitment",
    class_id: int | None = None,
    rng: random.Random | None = None,
) -> Character:
    """Tworzy nową losową postać gracza na wskazanej liście (3.3)."""
    player = get_player(session, player_id)
    return new_character(session, player, list_type, class_id, rng)


@transactional
def refresh_recruitment_list(
    session: Session, player_id: int, rng: random.Random | None = None
) -> list[Character]:
    """Losuje listę rekrutacji od nowa (3.4). Kandydaci nie trafiają na cmentarz."""
    player = get_player(session, player_id)
    return refill_recruitment(session, player, rng)
