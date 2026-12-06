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
# bohaterowie w drużynie na start gry (nazwy klas z danych stałych)
START_CHARACTER_CLASSES = ("Mag", "Tank")
# wszyscy bohaterowie gracza zginęli: tylu nowych, losowych dołącza do drużyny
REPLACEMENT_HEROES = 2
# listy z bohaterami gracza (kandydaci w karczmie się nie liczą)
HERO_LISTS = ("active", "infirmary", "psychiatric", "expedition")
# awatary na klasę: frontend/public/assets/heroes/<klasa>/1.png ... 16.png
AVATARS_PER_CLASS = 16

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
HEAL_HEALTH_COST = 500  # stała cena leczenia zdrowia do pełna (lecznica)
HEAL_PSYCHE_COST = 800  # stała cena leczenia psychiki do pełna (psychiatryk)
# opłata pobierana przy przeniesieniu postaci do budynku (stała cena leczenia);
# zwracana w całości, gdy postać wychodzi z budynku
WARD_STAY_COSTS = {"infirmary": HEAL_HEALTH_COST, "psychiatric": HEAL_PSYCHE_COST}
REROLL_RECRUITMENT_COST = 500  # NOWE

# --- ekwipunek --------------------------------------------------------------------
INVENTORY_WIDTH = 6
INVENTORY_HEIGHT = 4

# --- artefakt na start --------------------------------------------------------------
# Nowy gracz dostaje artefakt swojego miesiąca urodzenia (z daty urodzenia
# podanej przy rejestracji): miesiąc -> id artefaktu (artifact_definition).
BIRTH_MONTH_ARTIFACTS = {
    1: 1,  # styczeń: Amulet Strażnika Krypt
    2: 2,  # luty: Pierścień Cienia
    3: 3,  # marzec: Krwawy Kieł
    4: 4,  # kwiecień: Lampa Spokojnego Światła
    5: 5,  # maj: Różaniec Cierpliwych
    6: 6,  # czerwiec: Żelazne Serce
    7: 7,  # lipiec: Kamień Szybkości
    8: 8,  # sierpień: Księga Zakazanych Szeptów
    9: 9,  # wrzesień: Zwierciadło Mściciela
    10: 10,  # październik: Talizman Szczęścia
    11: 11,  # listopad: Zegar Wiedzy
    12: 12,  # grudzień: Amulet Ostatniej Szansy
}
# pole ekwipunku na startowy artefakt: 1/1 to lewy górny róg, czyli (0, 0)
START_ARTIFACT_CELL = (0, 0)

# --- wyprawa ----------------------------------------------------------------------
EXPEDITION_LEVEL_MULTIPLIER = 4
MIN_EXPEDITION_LEVEL = 1
CHEST_ITEM_COUNT = 3
EXPEDITION_ARTIFACT_REWARD_COUNT = 3  # 3 artefakty po sukcesie (2.11)
EXPEDITION_STATE_MAX_BYTES = 100_000  # NOWE
FIGHT_ID_MAX_LENGTH = 100  # ZAŁOŻENIE: maksymalna długość fight_id

# --- ranking i administrator (NOWE) -----------------------------------------------
LEADERBOARD_DEFAULT_LIMIT = 10
MAX_DB_INT = 2_147_483_647  # największa wartość kolumny INTEGER w PostgreSQL
MAX_LIST_POSITION = 100  # ZAŁOŻENIE: górna granica numeru miejsca w żądaniu
# złoto za walkę: kwota policzona przez klienta razy ten mnożnik (przed
# mnożnikami artefaktów)
FIGHT_GOLD_MULT = 3
FIGHT_MAX_GOLD = 1_000_000  # ZAŁOŻENIE: górna granica nagrody za jedną walkę
FIGHT_MAX_XP = 1_000_000
ADMIN_MAX_GOLD_CHANGE = 1_000_000
ADMIN_MAX_GRANT_COUNT = 20
ADMIN_LIST_MAX_LIMIT = 200
ADMIN_RESET_ALL_PHRASE = "RESET ALL"

# --- arena (walki gracz kontra gracz) ---------------------------------------------
ARENA_TURN_SECONDS = 30  # brak ruchu przez tyle sekund = przegrana
ARENA_KO_GOLD = 1000  # złoto za każdego pokonanego bohatera przeciwnika
ARENA_TIMEOUT_WIN_GOLD = 4000  # wygrana, bo przeciwnik nie wykonał ruchu
ARENA_QUEUE_STALE_SECONDS = 10  # kolejka bez odpytania tyle sekund: gracz wypada
ARENA_LOG_SIZE = 30  # ostatnie akcje w stanie walki
# pancerz bohaterów: redukcja obrażeń (%) na start według klasy, reszta 50%;
# ulepszony pancerz i artefakty (obrona ponad bazową klasy) dodają się
HERO_BASE_ARMOR = {"Tank": 85, "Berserk": 20}
DEFAULT_HERO_ARMOR = 50
MAX_HERO_ARMOR = 95
