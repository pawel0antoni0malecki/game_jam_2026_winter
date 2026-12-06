"""Wyprawa: start, zapis stanu, nagrody, mana, ewakuacja, koniec (3.12-3.19).

Klient liczy walki; serwer zapisuje skutki i stan wyprawy w expedition_state.
Wyprawa jest aktywna, gdy gracz ma wiersz w expedition_state.
"""

import json
import random

from sqlmodel import Session

from app.sqlmodule import config, static_data
from app.sqlmodule.arena import forbid_arena
from app.sqlmodule.characters import refill_recruitment
from app.sqlmodule.exceptions import (
    DuplicateRequestError,
    ExpeditionActiveError,
    GameValidationError,
    InvalidMoveError,
)
from app.sqlmodule.helpers import (
    artifact_effects,
    change_stats,
    characters_on_list,
    ensure_list_capacity,
    expedition_party,
    get_character,
    get_entry,
    get_expedition,
    get_player,
    get_rng,
    is_mage,
    record_stats,
    require_active_expedition,
    transactional,
    utc_now,
    validate_state_json,
)
from app.sqlmodule.lists import place_on_list
from app.sqlmodule.models import Artifact, CharacterListEntry, ExpeditionState
from app.sqlmodule.results import (
    ExpeditionEnd,
    ExpeditionStart,
    ExpeditionStateData,
    LevelReward,
    RewardsResult,
)
from app.sqlmodule.rules import (
    apply_level_ups,
    ceil_mul,
    effect_number,
    expedition_level,
    is_near_death,
    player_level_reward,
    player_xp_required,
    xp_required,
)


def state_data(expedition: ExpeditionState) -> ExpeditionStateData:
    return ExpeditionStateData(
        level=expedition.level,
        state=json.loads(expedition.state),
        rewarded_fights=json.loads(expedition.rewarded_fights),
        started_at=expedition.started_at,
        updated_at=expedition.updated_at,
    )


def random_artifacts(
    session: Session, player_id: int, count: int, rng: random.Random
) -> list[Artifact]:
    """count losowych artefaktów z katalogu (powtórzenia dozwolone)."""
    definitions = static_data.get_artifact_definitions()
    created = [
        Artifact(player_id=player_id, definition_id=rng.choice(definitions).id)
        for _ in range(count)
    ]
    session.add_all(created)
    session.flush()
    return created


@transactional
def start_expedition(
    session: Session, player_id: int, initial_state: str = "{}"
) -> ExpeditionStart:
    """Rozpoczyna wyprawę z drużyną z listy "expedition" (3.17)."""
    validate_state_json(initial_state)
    get_player(session, player_id, lock=True)
    if get_expedition(session, player_id) is not None:
        raise ExpeditionActiveError("Gracz ma już aktywną wyprawę")
    forbid_arena(session, player_id)
    party = expedition_party(session, player_id)
    if not party:
        raise InvalidMoveError("Wyprawa bez postaci jest niemożliwa")
    level = expedition_level(party)
    for member in party:
        if is_mage(member.class_id):
            member.mana = config.MAX_MANA
    now = utc_now()
    session.add(
        ExpeditionState(
            player_id=player_id,
            level=level,
            state=initial_state,
            started_at=now,
            updated_at=now,
        )
    )
    session.flush()
    return ExpeditionStart(expedition_level=level, party=party)


@transactional
def save_expedition_state(
    session: Session, player_id: int, state: str
) -> ExpeditionStateData:
    """Zapisuje stan wyprawy przysłany przez klient (JSON do 100 000 bajtów)."""
    validate_state_json(state)
    expedition = require_active_expedition(session, player_id)
    expedition.state = state
    expedition.updated_at = utc_now()
    session.flush()
    return state_data(expedition)


def get_expedition_state(
    session: Session, player_id: int
) -> ExpeditionStateData | None:
    """Stan aktywnej wyprawy albo None (wznowienie po zalogowaniu)."""
    get_player(session, player_id)
    expedition = get_expedition(session, player_id)
    return state_data(expedition) if expedition is not None else None


@transactional
def apply_fight_rewards(
    session: Session, player_id: int, fight_id: str, gold: int, xp: int
) -> RewardsResult:
    """Zapisuje nagrody za wygraną walkę policzone przez klienta (3.12).

    Złoto razy config.FIGHT_GOLD_MULT (i mnożniki artefaktów drużyny)."""
    for value in (gold, xp):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise GameValidationError(
                "gold i xp muszą być nieujemnymi liczbami całkowitymi"
            )
    if not isinstance(fight_id, str) or not fight_id.strip():
        raise GameValidationError("fight_id nie może być pusty")
    if len(fight_id) > config.FIGHT_ID_MAX_LENGTH:
        raise GameValidationError(
            f"fight_id może mieć najwyżej {config.FIGHT_ID_MAX_LENGTH} znaków"
        )
    player = get_player(session, player_id, lock=True)
    expedition = require_active_expedition(session, player_id)
    rewarded: list[str] = json.loads(expedition.rewarded_fights)
    if fight_id in rewarded:
        raise DuplicateRequestError(f"Nagrody za walkę {fight_id!r} już przyznano")

    party = expedition_party(session, player_id)
    party_effects = {m.id: artifact_effects(session, m) for m in party}

    gold_mult = 1.0
    for fx in party_effects.values():
        gold_mult *= effect_number(fx, "party_gold_mult", 1.0)
    granted_gold = ceil_mul(gold * config.FIGHT_GOLD_MULT, gold_mult)
    player.gold += granted_gold
    player.xp += xp

    for member in party:
        member.xp += ceil_mul(
            xp, effect_number(party_effects[member.id], "xp_mult", 1.0)
        )
    session.flush()

    died: list[str] = []
    for member in party:
        fx = party_effects[member.id]
        health = int(effect_number(fx, "health_per_fight", 0))
        psyche = int(effect_number(fx, "psyche_per_fight", 0))
        if health or psyche:
            result = change_stats(
                session, member, health_delta=health, psyche_delta=psyche
            )
            if result.died:
                died.append(result.name)

    expedition.rewarded_fights = json.dumps([*rewarded, fight_id])
    expedition.updated_at = utc_now()
    record_stats(session, player_id, fights_won=1, total_gold_earned=granted_gold)
    return RewardsResult(gold=granted_gold, xp=xp, died=died)


@transactional
def regenerate_mana(session: Session, player_id: int) -> list[tuple[int, int]]:
    """Po każdym pokoju: +MANA_REGEN_PER_ROOM każdemu magowi z drużyny (3.19)."""
    require_active_expedition(session, player_id)
    result: list[tuple[int, int]] = []
    for member in expedition_party(session, player_id):
        if member.mana is not None:
            member.mana = min(config.MAX_MANA, member.mana + config.MANA_REGEN_PER_ROOM)
            result.append((member.id or 0, member.mana))
    return result


@transactional
def evacuate_character(
    session: Session, player_id: int, character_id: int
) -> CharacterListEntry:
    """Umiejętność Przeniesienie: postać na skraju śmierci wraca na "active" (3.18)."""
    player = get_player(session, player_id)
    require_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    entry = get_entry(session, character)
    if entry.list_type != "expedition":
        raise InvalidMoveError("Postać nie jest na wyprawie")
    if not is_near_death(character.health, character.psyche):
        raise InvalidMoveError("Postać nie jest na skraju śmierci")
    ensure_list_capacity(session, player, "active")
    return place_on_list(session, entry, "active", None)


def close_expedition(
    session: Session,
    player_id: int,
    expedition: ExpeditionState,
    success: bool,
    rng: random.Random | None = None,
) -> ExpeditionEnd:
    """Zamknięcie wyprawy (bez commita); wspólne z admin_close_expedition."""
    rng = get_rng(rng)
    player = get_player(session, player_id)

    # 1. awans postaci z drużyny (zdrowie 100 tylko po awansie)
    level_ups: dict[int, int] = {}
    for member in expedition_party(session, player_id):
        member.level, member.xp, gained = apply_level_ups(
            member.level, member.xp, xp_required
        )
        if gained:
            member.health = config.MAX_HEALTH
            level_ups[member.id or 0] = member.level

    # 2. awans gracza i nagrody za każdy zdobyty poziom (także przy porażce)
    old_level = player.level
    player.level, player.xp, player_gained = apply_level_ups(
        player.level, player.xp, player_xp_required
    )
    level_rewards: list[LevelReward] = []
    artifacts: list[Artifact] = []
    for level in range(old_level + 1, player.level + 1):
        gold, artifact_count = player_level_reward(level)
        player.gold += gold
        artifacts += random_artifacts(session, player_id, artifact_count, rng)
        level_rewards.append(
            LevelReward(level=level, gold=gold, artifacts=artifact_count)
        )

    # 3. leczenie w lecznicy i psychiatryku
    for character in characters_on_list(session, player_id, "infirmary"):
        character.health = config.MAX_HEALTH
    for character in characters_on_list(session, player_id, "psychiatric"):
        character.psyche = config.MAX_PSYCHE

    # 4-5. nagrody za sukces: artefakty i skrzynia (skrzynia nie jest zapisywana)
    chest: list[static_data.ItemDefinitionData] = []
    if success:
        artifacts += random_artifacts(
            session, player_id, config.EXPEDITION_ARTIFACT_REWARD_COUNT, rng
        )
        items = static_data.get_item_definitions()
        chest = [rng.choice(items) for _ in range(config.CHEST_ITEM_COUNT)]

    # 6. nowa lista rekrutacji
    recruitment = refill_recruitment(session, player, rng)

    # 7. statystyki
    if success:
        record_stats(
            session,
            player_id,
            best_expedition_level=expedition.level,
            expeditions_won=1,
        )
    else:
        record_stats(session, player_id, expeditions_lost=1)

    # 8. koniec wyprawy
    session.delete(expedition)
    session.flush()
    return ExpeditionEnd(
        character_level_ups=level_ups,
        player_level_ups=player_gained,
        level_rewards=level_rewards,
        artifacts=artifacts,
        chest_items=chest,
        recruitment=recruitment,
    )


@transactional
def finish_expedition(
    session: Session,
    player_id: int,
    success: bool,
    rng: random.Random | None = None,
) -> ExpeditionEnd:
    """Zamyka wyprawę: awanse, leczenie, nagrody, nowa karczma (3.13).

    Drugie wywołanie daje NoActiveExpeditionError (ochrona przed podwójnym
    zakończeniem). Porzucenie wyprawy = finish_expedition(..., success=False).
    """
    get_player(session, player_id, lock=True)
    expedition = require_active_expedition(session, player_id)
    return close_expedition(session, player_id, expedition, success, rng)
