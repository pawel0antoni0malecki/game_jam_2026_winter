"""Stałe gry (1.6). Wartości liczbowe to propozycje do zbalansowania: zmieniaj je
tylko tutaj. Stałe poziomów przeciwników należą do konfiguracji klienta."""

# --- listy i umiejętności -------------------------------------------------------
LIST_TYPES = ("active", "recruitment", "infirmary", "psychiatric", "expedition")
SKILL_TARGETS = ("self", "ally", "allies", "enemy", "enemies")
CLASS_COUNT = 6
SKILLS_PER_CLASS = 6
CHARACTER_SKILL_SLOTS = 4  # postać ma dokładnie 4 umiejętności
MAGE_CLASS_NAME = "Mag"  # jedyna klasa z maną (2.14)

# --- gracz ----------------------------------------------------------------------
AVATAR_MIN = 1
AVATAR_MAX = 10
NICK_MAX_LENGTH = 32
START_GOLD = 1000

# --- postać ----------------------------------------------------------------------
MAX_HEALTH = 100
MAX_PSYCHE = 100
MAX_MANA = 100
MANA_REGEN_PER_ROOM = 30
MAX_GEAR_LEVEL = 3
NEAR_DEATH_THRESHOLD = 0.2

# --- psychika i statystyki bojowe -------------------------------------------------
PSYCHE_STEP = 10
DAMAGE_BONUS_PER_STEP = 0.4
HIT_PENALTY_PER_STEP = 0.1
WEAPON_DAMAGE_BONUS_PER_LEVEL = 0.15
ARMOR_DEFENSE_BONUS_PER_LEVEL = 5
CHARACTER_LEVEL_ATTACK_BONUS = 0.05
MAX_CHARACTER_DEFENSE = 75

# --- xp i poziomy -----------------------------------------------------------------
BASE_LEVEL_XP = 1000
LEVEL_XP_MULTIPLIER = 1.5
PLAYER_BASE_LEVEL_XP = 10000
PLAYER_LEVEL_GOLD_REWARD = 500  # NOWE: złoto = 500 * nowy poziom gracza
PLAYER_LEVEL_ARTIFACT_EVERY = 3  # NOWE: artefakt co 3 poziomy gracza

# --- listy, budynki, koszty -------------------------------------------------------
MAX_OWNED_CHARACTERS = 16
MAX_EXPEDITION_SIZE = 4
MAX_BUILDING_CAPACITY = 3
MAX_TAVERN_LEVEL = 3
TAVERN_LIMITS = {1: 2, 2: 5, 3: 8}
RECRUITMENT_COST = 1000
UPGRADE_COSTS = {1: 2500, 2: 4000}  # broń i pancerz: poziom obecny -> koszt
BUILDING_CAPACITY_UPGRADE_COSTS = {1: 7500, 2: 15000}  # lecznica, psychiatryk
TAVERN_UPGRADE_COSTS = {1: 10000, 2: 25000}
HEAL_HEALTH_COST_PER_POINT = 5  # NOWE
HEAL_PSYCHE_COST_PER_POINT = 8  # NOWE
REROLL_RECRUITMENT_COST = 500  # NOWE

# --- ekwipunek --------------------------------------------------------------------
INVENTORY_WIDTH = 12
INVENTORY_HEIGHT = 8

# --- wyprawa ----------------------------------------------------------------------
EXPEDITION_LEVEL_MULTIPLIER = 4
MIN_EXPEDITION_LEVEL = 1
CHEST_ITEM_COUNT = 3
EXPEDITION_ARTIFACT_REWARD_COUNT = 3  # 3 artefakty po sukcesie (2.11)
EXPEDITION_STATE_MAX_BYTES = 100_000  # NOWE
FIGHT_ID_MAX_LENGTH = 100  # ZAŁOŻENIE: maksymalna długość fight_id

# --- ranking i administrator (NOWE) -----------------------------------------------
LEADERBOARD_DEFAULT_LIMIT = 10
ADMIN_MAX_GOLD_CHANGE = 1_000_000
ADMIN_MAX_GRANT_COUNT = 20
ADMIN_LIST_MAX_LIMIT = 200
ADMIN_RESET_ALL_PHRASE = "RESET ALL"
