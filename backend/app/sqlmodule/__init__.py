"""Moduł bazy danych i logiki serwera gry (sqlmodule).

Publiczne funkcje gry i administratora. Każda przyjmuje session jako
pierwszy argument i (poza odczytami) jest jedną transakcją.
Pakiet nie importuje app.models (cykl importów): tabelę user wskazuje
tylko przez SQL (helpers.USER_TABLE).
"""

from app.sqlmodule.admin import (
    admin_audit_all,
    admin_audit_player,
    admin_clear_inventory,
    admin_close_expedition,
    admin_create_character,
    admin_delete_artifact,
    admin_delete_character,
    admin_delete_player_profile,
    admin_get_overview,
    admin_get_player_dump,
    admin_grant_artifact,
    admin_grant_gold,
    admin_grant_item,
    admin_heal_character,
    admin_kill_character,
    admin_list_active_expeditions,
    admin_list_players,
    admin_move_character,
    admin_refresh_recruitment,
    admin_reseed_static_data,
    admin_reset_all_game_data,
    admin_reset_player,
    admin_set_building_level,
    admin_set_character,
    admin_set_player_progress,
)
from app.sqlmodule.arena import (
    ArenaStatus,
    arena_action,
    arena_match_version,
    arena_status,
    get_arena_match,
    join_arena,
    leave_arena_queue,
    load_state,
)
from app.sqlmodule.artifacts import (
    delete_artifact,
    equip_artifact,
    place_artifact,
    unequip_artifact,
)
from app.sqlmodule.audit import audit_all_players, audit_player
from app.sqlmodule.characters import create_character, refresh_recruitment_list
from app.sqlmodule.expedition import (
    apply_fight_rewards,
    evacuate_character,
    finish_expedition,
    get_expedition_state,
    regenerate_mana,
    save_expedition_state,
    start_expedition,
)
from app.sqlmodule.inventory import (
    add_inventory_item,
    check_inventory_placement,
    discard_inventory_item,
    place_inventory_item,
    remove_inventory_item,
    use_inventory_item,
)
from app.sqlmodule.leaderboard import get_leaderboard, get_player_stats
from app.sqlmodule.lists import move_character, recruit_character, swap_characters
from app.sqlmodule.notices import dismiss_notice, get_notices
from app.sqlmodule.players import (
    change_nick,
    create_player_profile,
    get_player_by_user_id,
)
from app.sqlmodule.queries import seed_static_data
from app.sqlmodule.reads import (
    get_all_lists,
    get_artifacts,
    get_cemetery,
    get_character,
    get_character_combat_stats,
    get_characters,
    get_inventory,
    get_player,
)
from app.sqlmodule.services import heal_character, reroll_recruitment
from app.sqlmodule.stats import change_character_stats
from app.sqlmodule.upgrades import upgrade_building, upgrade_character_gear

__all__ = [
    "dismiss_notice",
    "get_notices",
    "ArenaStatus",
    "arena_action",
    "arena_match_version",
    "arena_status",
    "get_arena_match",
    "join_arena",
    "leave_arena_queue",
    "load_state",
    "add_inventory_item",
    "admin_audit_all",
    "admin_audit_player",
    "admin_clear_inventory",
    "admin_close_expedition",
    "admin_create_character",
    "admin_delete_artifact",
    "admin_delete_character",
    "admin_delete_player_profile",
    "admin_get_overview",
    "admin_get_player_dump",
    "admin_grant_artifact",
    "admin_grant_gold",
    "admin_grant_item",
    "admin_heal_character",
    "admin_kill_character",
    "admin_list_active_expeditions",
    "admin_list_players",
    "admin_move_character",
    "admin_refresh_recruitment",
    "admin_reseed_static_data",
    "admin_reset_all_game_data",
    "admin_reset_player",
    "admin_set_building_level",
    "admin_set_character",
    "admin_set_player_progress",
    "apply_fight_rewards",
    "audit_all_players",
    "audit_player",
    "change_character_stats",
    "change_nick",
    "check_inventory_placement",
    "create_character",
    "create_player_profile",
    "delete_artifact",
    "discard_inventory_item",
    "equip_artifact",
    "place_artifact",
    "evacuate_character",
    "finish_expedition",
    "get_all_lists",
    "get_artifacts",
    "get_cemetery",
    "get_character",
    "get_character_combat_stats",
    "get_characters",
    "get_expedition_state",
    "get_inventory",
    "get_leaderboard",
    "get_player",
    "get_player_by_user_id",
    "get_player_stats",
    "heal_character",
    "move_character",
    "place_inventory_item",
    "recruit_character",
    "refresh_recruitment_list",
    "regenerate_mana",
    "remove_inventory_item",
    "reroll_recruitment",
    "save_expedition_state",
    "seed_static_data",
    "start_expedition",
    "swap_characters",
    "unequip_artifact",
    "upgrade_building",
    "upgrade_character_gear",
    "use_inventory_item",
]
