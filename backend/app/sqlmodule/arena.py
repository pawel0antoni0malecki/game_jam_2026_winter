"""Arena: walka gracz kontra gracz liczona wyłącznie przez serwer.

Kolejka: pierwszy wolny gracz czekający na arenie dostaje za przeciwnika
następnego, który kliknie „Walcz” (bez porównywania siły drużyn).

Walka: drużyny z listy "expedition" (kopie: bohaterowie nie giną, po walce
wracają pełni zdrowia, bo w bazie nic się im nie zmienia). Tura: gracze
na zmianę wykonują ruch jedną postacią; gdy jednemu skończą się postacie,
które mogą działać, drugi rusza resztą po kolei. Gdy wszyscy wykonali
ruch, zaczyna się nowa tura. Klient wysyła tylko akcję (kto, czym, w kogo);
serwer liczy trafienie, obrażenia i leczenie, zapisuje je w dzienniku
i podbija `version`. Klienci co 0,5 s porównują swoją wersję z wersją
serwera i przy różnicy pobierają cały stan.

Koniec: gdy jedna strona nie ma już żywych bohaterów, każdy gracz dostaje
ARENA_KO_GOLD za każdego pokonanego bohatera przeciwnika. Brak ruchu przez
ARENA_TURN_SECONDS: gracz, którego jest tura, przegrywa bez złota,
a przeciwnik dostaje ARENA_TIMEOUT_WIN_GOLD.
"""

import json
import random
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlmodel import Session, col, or_, select

from app.sqlmodule import config, static_data
from app.sqlmodule.exceptions import (
    ExpeditionActiveError,
    GameValidationError,
    InvalidMoveError,
    NotFoundError,
)
from app.sqlmodule.helpers import (
    artifact_effects,
    character_skills,
    characters_on_list,
    get_expedition,
    get_player,
    get_rng,
    record_stats,
    transactional,
    utc_now,
)
from app.sqlmodule.models import ArenaMatch, ArenaQueueEntry, Character, Player
from app.sqlmodule.rules import character_combat_stats, parse_effects

BASIC_ATTACK = {
    "id": 0,
    "name": "Atak",
    "description": "Zwykły cios bronią w jednego wroga. Bez odnowienia.",
    "target": "enemy",
    "power": 1.0,
    "duration": 0,
    "cooldown": 0,
    "effects": "",
}


@dataclass
class ArenaStatus:
    status: str  # idle | waiting | matched
    match_id: int | None = None


# --- pomocnicze ----------------------------------------------------------------------


def hero_armor(class_name: str, defense: float, class_defense: float) -> int:
    """Redukcja obrażeń pancerzem (%): klasa na start + bonus ponad bazę."""
    base = config.HERO_BASE_ARMOR.get(class_name, config.DEFAULT_HERO_ARMOR)
    return int(min(config.MAX_HERO_ARMOR, base + max(0.0, defense - class_defense)))


def _number(fx: dict[str, float | str], key: str, default: float = 0.0) -> float:
    value = fx.get(key, default)
    return float(value) if isinstance(value, int | float) else default


def active_match(session: Session, player_id: int) -> ArenaMatch | None:
    return session.exec(
        select(ArenaMatch).where(
            ArenaMatch.status == "active",
            or_(
                col(ArenaMatch.player1_id) == player_id,
                col(ArenaMatch.player2_id) == player_id,
            ),
        )
    ).first()


def forbid_arena(session: Session, player_id: int) -> None:
    """Wyprawa niedostępna, gdy gracz czeka na arenie albo walczy."""
    if session.get(ArenaQueueEntry, player_id) is not None:
        raise InvalidMoveError("Najpierw wyjdź z kolejki na arenie")
    if active_match(session, player_id) is not None:
        raise InvalidMoveError("Trwa walka na arenie")


def _unit(session: Session, character: Character, owner: int) -> dict[str, Any]:
    """Kopia bohatera do walki: pełne zdrowie, statystyki z chwili startu."""
    assert character.id is not None
    character_class = static_data.get_class(character.class_id)
    stats = character_combat_stats(
        character_class,
        character.level,
        character.weapon_level,
        character.armor_level,
        character.psyche,
        artifact_effects(session, character),
    )
    skills = [
        static_data.get_skill(s.skill_id)
        for s in character_skills(session, character.id)
    ]
    return {
        "uid": f"{owner}-{character.id}",
        "owner": owner,
        "character_id": character.id,
        "name": character.name,
        "class_id": character.class_id,
        "class_name": character_class.name,
        "avatar": character.avatar,
        "level": character.level,
        "health": config.MAX_HEALTH,
        "psyche": character.psyche,
        "mana": config.MAX_MANA if character.mana is not None else None,
        "attack": stats["attack"],
        "accuracy": stats["accuracy"],
        "armor": hero_armor(
            character_class.name, stats["defense"], character_class.defense
        ),
        "speed": stats["speed"],
        "damage_dealt": stats["damage_dealt_mult"],
        "damage_taken": stats["damage_taken_mult"],
        "skills": [BASIC_ATTACK]
        + [
            {
                "id": s.id,
                "name": s.name,
                "description": s.description,
                "target": s.target,
                "power": s.power,
                "duration": s.duration,
                "cooldown": s.cooldown,
                "effects": s.effects,
            }
            for s in skills
        ],
        "acted": False,
        "stunned": 0,
        "taunt": 0,
        "cooldowns": {},
        "effects": [],  # {"kind", "value", "turns"}
    }


def load_state(match: ArenaMatch) -> dict[str, Any]:
    state: dict[str, Any] = json.loads(match.state)
    return state


def _save(match: ArenaMatch, state: dict[str, Any], new_turn: bool) -> None:
    match.state = json.dumps(state, separators=(",", ":"), ensure_ascii=False)
    match.version += 1
    if new_turn:
        match.turn_started_at = utc_now()


def _alive(state: dict[str, Any], owner: int) -> list[dict[str, Any]]:
    return [u for u in state["units"] if u["owner"] == owner and u["health"] > 0]


def _ready(state: dict[str, Any], owner: int) -> list[dict[str, Any]]:
    return [u for u in _alive(state, owner) if not u["acted"] and u["stunned"] <= 0]


def _opponent(match: ArenaMatch, player_id: int) -> int:
    return match.player2_id if player_id == match.player1_id else match.player1_id


def _sum(unit: dict[str, Any], kind: str) -> float:
    return float(sum(e["value"] for e in unit["effects"] if e["kind"] == kind))


def _product(unit: dict[str, Any], kind: str) -> float:
    result = 1.0
    for e in unit["effects"]:
        if e["kind"] == kind:
            result *= e["value"]
    return result


def _log(state: dict[str, Any], entry: dict[str, Any]) -> None:
    state["seq"] = state.get("seq", 0) + 1
    entry = {"seq": state["seq"], "round": state["round"], **entry}
    state["log"] = (state["log"] + [entry])[-config.ARENA_LOG_SIZE :]


# --- kolejka ---------------------------------------------------------------------------


def _start_match(session: Session, first: int, second: int) -> ArenaMatch:
    units = [
        _unit(session, c, owner)
        for owner in (first, second)
        for c in characters_on_list(session, owner, "expedition")
    ]
    state = {
        "round": 1,
        "turn": first,
        "units": units,
        "log": [],
        "seq": 0,
        "kills": {str(first): 0, str(second): 0},
        "rewards": {},
    }
    match = ArenaMatch(
        player1_id=first,
        player2_id=second,
        state=json.dumps(state, separators=(",", ":"), ensure_ascii=False),
    )
    session.add(match)
    session.flush()
    return match


@transactional
def join_arena(session: Session, player_id: int) -> ArenaStatus:
    """„Walcz”: walka z pierwszym czekającym albo miejsce w kolejce."""
    get_player(session, player_id, lock=True)
    match = active_match(session, player_id)
    if match is not None:
        return ArenaStatus("matched", match.id)
    if get_expedition(session, player_id) is not None:
        raise ExpeditionActiveError("Drużyna jest na wyprawie")
    if not characters_on_list(session, player_id, "expedition"):
        raise InvalidMoveError("Umieść na arenie co najmniej jednego bohatera")
    own = session.get(ArenaQueueEntry, player_id)
    if own is not None:
        own.seen_at = utc_now()
        return ArenaStatus("waiting")
    # pierwszy czekający (bez porównywania siły); zablokowany wiersz
    # kolejki: dwóch nowych graczy nie weźmie tego samego przeciwnika
    stale = utc_now() - timedelta(seconds=config.ARENA_QUEUE_STALE_SECONDS)
    waiting = session.exec(
        select(ArenaQueueEntry)
        .where(
            ArenaQueueEntry.player_id != player_id,
            col(ArenaQueueEntry.seen_at) >= stale,
        )
        .order_by(col(ArenaQueueEntry.joined_at))
        .with_for_update(skip_locked=True)
    ).first()
    if waiting is None:
        session.add(ArenaQueueEntry(player_id=player_id))
        session.flush()
        return ArenaStatus("waiting")
    opponent = waiting.player_id
    session.delete(waiting)
    if not characters_on_list(session, opponent, "expedition"):
        # przeciwnik w międzyczasie zabrał drużynę: czekamy na następnego
        session.add(ArenaQueueEntry(player_id=player_id))
        session.flush()
        return ArenaStatus("waiting")
    match = _start_match(session, opponent, player_id)
    return ArenaStatus("matched", match.id)


@transactional
def leave_arena_queue(session: Session, player_id: int) -> ArenaStatus:
    get_player(session, player_id)
    entry = session.get(ArenaQueueEntry, player_id)
    if entry is not None:
        session.delete(entry)
    match = active_match(session, player_id)
    if match is not None:
        return ArenaStatus("matched", match.id)
    return ArenaStatus("idle")


@transactional
def arena_status(session: Session, player_id: int) -> ArenaStatus:
    """Czy gracz czeka, walczy (id walki), czy nic."""
    get_player(session, player_id)
    match = active_match(session, player_id)
    if match is not None:
        _expire(session, match)
        # po czasie walka mogła się właśnie skończyć: klient pobierze wynik
        return ArenaStatus("matched", match.id)
    entry = session.get(ArenaQueueEntry, player_id)
    if entry is not None:
        entry.seen_at = utc_now()  # wciąż czeka (strona otwarta)
        return ArenaStatus("waiting")
    return ArenaStatus("idle")


# --- walka -----------------------------------------------------------------------------


def _get_match(
    session: Session, player_id: int, match_id: int, lock: bool
) -> ArenaMatch:
    statement = select(ArenaMatch).where(ArenaMatch.id == match_id)
    if lock:
        statement = statement.with_for_update()
    match = session.exec(statement).first()
    if match is None or player_id not in (match.player1_id, match.player2_id):
        raise NotFoundError(f"Nie ma walki {match_id}")
    return match


def _finish(
    session: Session,
    match: ArenaMatch,
    state: dict[str, Any],
    winner: int,
    reason: str,
) -> None:
    loser = _opponent(match, winner)
    if reason == "timeout":
        rewards = {winner: config.ARENA_TIMEOUT_WIN_GOLD, loser: 0}
    else:
        rewards = {
            p: config.ARENA_KO_GOLD * state["kills"].get(str(p), 0)
            for p in (winner, loser)
        }
    for player_id, gold in rewards.items():
        player = session.get(Player, player_id)
        if player is not None and gold > 0:
            player.gold += gold
            record_stats(session, player_id, total_gold_earned=gold)
    state["rewards"] = {str(p): g for p, g in rewards.items()}
    match.status = "finished"
    match.winner_id = winner
    match.end_reason = reason


def _expire(session: Session, match: ArenaMatch) -> None:
    """Brak ruchu przez ARENA_TURN_SECONDS: gracz, którego tura, przegrywa."""
    if match.status != "active":
        return
    deadline = match.turn_started_at + timedelta(seconds=config.ARENA_TURN_SECONDS)
    if utc_now() < deadline:
        return
    state = load_state(match)
    idle = state["turn"]
    _finish(session, match, state, _opponent(match, idle), "timeout")
    _log(state, {"type": "timeout", "player": idle})
    _save(match, state, new_turn=False)
    session.flush()


@transactional
def arena_match_version(session: Session, player_id: int, match_id: int) -> ArenaMatch:
    """Lekki odczyt co 0,5 s: wersja stanu (i koniec tury po czasie)."""
    match = _get_match(session, player_id, match_id, lock=True)
    _expire(session, match)
    return match


@transactional
def get_arena_match(session: Session, player_id: int, match_id: int) -> ArenaMatch:
    """Pełny stan walki (gdy wersja klienta jest starsza)."""
    match = _get_match(session, player_id, match_id, lock=True)
    _expire(session, match)
    return match


def _check_target(
    state: dict[str, Any],
    unit: dict[str, Any],
    skill: dict[str, Any],
    target_uid: str | None,
) -> list[dict[str, Any]]:
    """Cele akcji według rodzaju umiejętności (z walidacją wyboru gracza)."""
    owner = unit["owner"]
    enemy_owner = next(
        (u["owner"] for u in state["units"] if u["owner"] != owner), None
    )
    enemies = _alive(state, enemy_owner) if enemy_owner is not None else []
    allies = _alive(state, owner)
    kind = skill["target"]
    if kind == "enemies":
        return enemies
    if kind == "allies":
        return allies
    if kind == "self":
        return [unit]
    pool = enemies if kind == "enemy" else allies
    chosen = next((u for u in pool if u["uid"] == target_uid), None)
    if chosen is None:
        side = "wroga" if kind == "enemy" else "sojusznika"
        raise GameValidationError(f"{skill['name']}: wybierz żywego {side}")
    if kind == "enemy" and not parse_effects(skill["effects"]).get("ignore_taunt"):
        taunting = next((u for u in enemies if u["taunt"] > 0), None)
        if taunting is not None and taunting is not chosen:
            raise GameValidationError(
                f"{taunting['name']} prowokuje: atak musi trafić w niego"
            )
    return [chosen]


def _resolve(
    state: dict[str, Any],
    unit: dict[str, Any],
    skill: dict[str, Any],
    targets: list[dict[str, Any]],
    rng: random.Random,
) -> None:
    fx = parse_effects(skill["effects"])
    mana_cost = int(_number(fx, "mana_cost"))
    if mana_cost:
        unit["mana"] = (unit["mana"] or 0) - mana_cost
    if skill["cooldown"] > 0:
        unit["cooldowns"][str(skill["id"])] = skill["cooldown"] + 1
    duration = int(skill["duration"])
    results: list[dict[str, Any]] = []
    hostile = skill["target"] in ("enemy", "enemies")
    for target in targets:
        result: dict[str, Any] = {"uid": target["uid"]}
        if hostile:
            if rng.random() * 100 >= unit["accuracy"]:
                result["missed"] = True
                results.append(result)
                continue
            if skill["power"] > 0:
                armor = target["armor"] + _sum(target, "defense_bonus")
                armor *= 1 - _number(fx, "ignore_defense")
                armor = max(0.0, min(config.MAX_HERO_ARMOR, armor))
                raw = (
                    unit["attack"]
                    * skill["power"]
                    * unit["damage_dealt"]
                    * _product(unit, "damage_dealt_mult")
                )
                damage = max(
                    1,
                    round(
                        raw
                        * (1 - armor / 100)
                        * target["damage_taken"]
                        * _product(target, "damage_taken_mult")
                    ),
                )
                damage = min(damage, target["health"])
                target["health"] -= damage
                result["damage"] = damage
                steal = _number(fx, "lifesteal")
                if steal:
                    healed = min(
                        config.MAX_HEALTH - unit["health"], round(damage * steal)
                    )
                    unit["health"] += healed
                    result["lifesteal"] = healed
                if target["health"] <= 0:
                    result["knocked_out"] = True
                    kills = state["kills"]
                    kills[str(unit["owner"])] = kills.get(str(unit["owner"]), 0) + 1
            stun = int(_number(fx, "stun") or _number(fx, "freeze"))
            if stun and target["health"] > 0:
                target["stunned"] = max(target["stunned"], stun)
                result["stunned"] = True
            if _number(fx, "dot") and duration:
                target["effects"].append(
                    {
                        "kind": "dot",
                        "value": round(unit["attack"] * _number(fx, "dot")),
                        "turns": duration,
                        "source": unit["owner"],
                    }
                )
            if _number(fx, "defense_reduction") and duration:
                target["effects"].append(
                    {
                        "kind": "defense_bonus",
                        "value": -_number(fx, "defense_reduction"),
                        "turns": duration,
                    }
                )
        else:
            heal = _number(fx, "heal")
            if heal:
                healed = min(
                    config.MAX_HEALTH - target["health"],
                    round(config.MAX_HEALTH * heal),
                )
                target["health"] += healed
                result["healed"] = healed
            if _number(fx, "hot") and duration:
                target["effects"].append(
                    {
                        "kind": "hot",
                        "value": round(config.MAX_HEALTH * _number(fx, "hot")),
                        "turns": duration,
                    }
                )
            for kind in ("defense_bonus", "damage_taken_mult", "damage_dealt_mult"):
                if _number(fx, kind) and duration:
                    target["effects"].append(
                        {"kind": kind, "value": _number(fx, kind), "turns": duration}
                    )
        results.append(result)
    if _number(fx, "taunt"):
        unit["taunt"] = max(unit["taunt"], duration or 1)
    _log(
        state,
        {
            "type": "action",
            "player": unit["owner"],
            "actor": unit["uid"],
            "skill_id": skill["id"],
            "skill": skill["name"],
            "targets": results,
        },
    )


def _new_round(match: ArenaMatch, state: dict[str, Any]) -> None:
    """Koniec tury: trucizny i leczenie w czasie, upływ efektów, nowa tura."""
    for unit in state["units"]:
        if unit["health"] <= 0:
            continue
        dot = round(_sum(unit, "dot"))
        hot = round(_sum(unit, "hot"))
        if dot:
            dealt = min(dot, unit["health"])
            unit["health"] -= dealt
            entry: dict[str, Any] = {"uid": unit["uid"], "damage": dealt}
            if unit["health"] <= 0:
                entry["knocked_out"] = True
                source = str(_opponent(match, unit["owner"]))
                state["kills"][source] = state["kills"].get(source, 0) + 1
            _log(state, {"type": "dot", "targets": [entry]})
        if hot and unit["health"] > 0:
            healed = min(config.MAX_HEALTH - unit["health"], hot)
            unit["health"] += healed
        unit["effects"] = [
            {**e, "turns": e["turns"] - 1} for e in unit["effects"] if e["turns"] > 1
        ]
        unit["cooldowns"] = {
            k: v - 1 for k, v in unit["cooldowns"].items() if v - 1 > 0
        }
        unit["taunt"] = max(0, unit["taunt"] - 1)
        unit["acted"] = False
        # ogłuszony traci ruch w tej turze
        if unit["stunned"] > 0:
            unit["acted"] = True
            unit["stunned"] -= 1
    state["round"] += 1


def _winner(match: ArenaMatch, state: dict[str, Any]) -> int | None:
    alive1 = _alive(state, match.player1_id)
    alive2 = _alive(state, match.player2_id)
    if not alive2:
        return match.player1_id
    if not alive1:
        return match.player2_id
    return None


def _next_turn(match: ArenaMatch, state: dict[str, Any], current: int) -> None:
    """Na zmianę; gdy jednemu skończą się postacie, drugi rusza resztą."""
    other = _opponent(match, current)
    for _ in range(10):  # kolejne tury, gdyby wszyscy byli ogłuszeni
        if _ready(state, other):
            state["turn"] = other
            return
        if _ready(state, current):
            state["turn"] = current
            return
        _new_round(match, state)
        if _winner(match, state) is not None:
            return
        # każdą turę zaczyna gracz 1, potem gracz 2 i tak na zmianę
        current, other = match.player2_id, match.player1_id
    state["turn"] = current


@transactional
def arena_action(
    session: Session,
    player_id: int,
    match_id: int,
    unit_uid: str,
    skill_id: int,
    target_uid: str | None = None,
    rng: random.Random | None = None,
) -> ArenaMatch:
    """Ruch jedną postacią: serwer liczy skutki i przekazuje turę dalej."""
    rng = get_rng(rng)
    match = _get_match(session, player_id, match_id, lock=True)
    _expire(session, match)
    if match.status != "active":
        raise InvalidMoveError("Walka już się skończyła")
    state = load_state(match)
    if state["turn"] != player_id:
        raise InvalidMoveError("Teraz ruch przeciwnika")
    unit = next((u for u in state["units"] if u["uid"] == unit_uid), None)
    if unit is None or unit["owner"] != player_id:
        raise NotFoundError("To nie twój bohater")
    if unit["health"] <= 0:
        raise InvalidMoveError(f"{unit['name']} jest pokonany")
    if unit["acted"]:
        raise InvalidMoveError(f"{unit['name']} wykonał już ruch w tej turze")
    if unit["stunned"] > 0:
        raise InvalidMoveError(f"{unit['name']} jest ogłuszony")
    skill = next((s for s in unit["skills"] if s["id"] == skill_id), None)
    if skill is None:
        raise NotFoundError("Bohater nie ma tej umiejętności")
    fx = parse_effects(skill["effects"])
    if fx.get("passive"):
        raise InvalidMoveError(f"{skill['name']} działa sama (bierna)")
    if unit["cooldowns"].get(str(skill_id), 0) > 0:
        raise InvalidMoveError(f"{skill['name']}: jeszcze się odnawia")
    mana_cost = int(_number(fx, "mana_cost"))
    if mana_cost and (unit["mana"] or 0) < mana_cost:
        raise InvalidMoveError(f"Za mało many na {skill['name']}")
    targets = _check_target(state, unit, skill, target_uid)

    _resolve(state, unit, skill, targets, rng)
    unit["acted"] = True
    winner = _winner(match, state)
    if winner is None:
        _next_turn(match, state, player_id)
        winner = _winner(match, state)
    if winner is not None:
        _finish(session, match, state, winner, "knockout")
    _save(match, state, new_turn=True)
    session.flush()
    return match
