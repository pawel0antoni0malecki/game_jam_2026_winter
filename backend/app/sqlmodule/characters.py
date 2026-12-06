"""Tworzenie postaci i lista rekrutacji (3.3, 3.4)."""

import random

from sqlmodel import Session, col, select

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
from app.sqlmodule.models import (
    Character,
    CharacterListEntry,
    CharacterSkill,
    ListType,
    Player,
    PlayerNotice,
)
from app.sqlmodule.rules import list_limit


def pick_avatar(
    session: Session, player_id: int, class_id: int, rng: random.Random
) -> int:
    """Losowy awatar klasy, którego nie ma żadna żyjąca postać gracza tej
    klasy (na żadnej liście). Gdy wszystkie są zajęte (ponad 16 postaci
    jednej klasy), najrzadziej używany."""
    used = session.exec(
        select(Character.avatar).where(
            Character.player_id == player_id, Character.class_id == class_id
        )
    ).all()
    avatars = range(1, config.AVATARS_PER_CLASS + 1)
    free = [a for a in avatars if a not in used]
    if free:
        return rng.choice(free)
    fewest = min(used.count(a) for a in avatars)
    return rng.choice([a for a in avatars if used.count(a) == fewest])


def give_start_characters(
    session: Session, player: Player, rng: random.Random | None = None
) -> list[Character]:
    """Bohaterowie na start gry w drużynie (config.START_CHARACTER_CLASSES)."""
    by_name = {c.name: c.id for c in static_data.get_classes()}
    return [
        new_character(session, player, "active", class_id=by_name[name], rng=rng)
        for name in config.START_CHARACTER_CLASSES
    ]


def replace_fallen_party(
    session: Session, player_id: int, rng: random.Random | None = None
) -> list[Character]:
    """Po śmierci ostatniego bohatera: REPLACEMENT_HEROES nowych, losowych na
    liście active i powiadomienie dla gracza (zawsze ma czym grać)."""
    alive = session.exec(
        select(CharacterListEntry.character_id)
        .join(Character, col(Character.id) == col(CharacterListEntry.character_id))
        .where(
            Character.player_id == player_id,
            col(CharacterListEntry.list_type).in_(config.HERO_LISTS),
        )
    ).first()
    if alive is not None:
        return []
    player = session.get(Player, player_id)
    if player is None:
        return []
    heroes = [
        new_character(session, player, "active", rng=rng)
        for _ in range(config.REPLACEMENT_HEROES)
    ]
    classes = {c.id: c.name for c in static_data.get_classes()}
    names = ", ".join(f"{h.name} ({classes[h.class_id]})" for h in heroes)
    session.add(
        PlayerNotice(
            player_id=player_id,
            kind="new_heroes",
            title="Nowi bohaterowie",
            text=(
                f"Wszyscy twoi bohaterowie polegli. Do drużyny dołączają nowi: {names}."
            ),
        )
    )
    session.flush()
    return heroes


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
        avatar=pick_avatar(session, player.id, class_id, rng),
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
            list_type=ListType(list_type),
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


def top_up_recruitment(
    session: Session, player: Player, rng: random.Random | None = None
) -> list[Character]:
    """Dolosowuje kandydatów na wolne miejsca w karczmie (obecni zostają),
    np. po rozbudowie karczmy."""
    assert player.id is not None
    rng = get_rng(rng)
    free = list_limit("recruitment", player) - len(
        characters_on_list(session, player.id, "recruitment")
    )
    return [
        new_character(session, player, "recruitment", rng=rng)
        for _ in range(max(0, free))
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
