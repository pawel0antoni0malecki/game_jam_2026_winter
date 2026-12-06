"""Dane stałe gry (sekcja 4 dokumentacji). Źródło prawdy, odczyt: static_data.py.

Do bazy (tylko to, do czego odwołują się klucze obce) kopiuje je
seed_static_data: klasy, umiejętności, katalog artefaktów i katalog
przedmiotów. Przeciwników (ENEMIES, ENEMY_SKILLS) nie ma w bazie (2.18).

Nazwy i opisy są przepisane dokładnie z dokumentacji (także literówki,
np. "Żelazna Bastion", "Kojaca Fala"). Wartości liczbowe to propozycje do
zbalansowania (2.13): zmieniaj je tylko tutaj.

Format:
  - effects / effect: "klucz=wartość" oddzielone "; ", "" = brak efektów
    (w dokumentacji "-", 6.1),
  - shape przedmiotu: krotka komórek (dx, dy), w bazie zapisywana jako JSON.
"""

from typing import Any

# --- 4.1 / 6.4.2 klasy postaci (id 1-6) ----------------------------------------

CHARACTER_CLASSES: tuple[dict[str, Any], ...] = (
    {"id": 1, "name": "Tank", "attack": 12, "accuracy": 80, "defense": 30, "speed": 3},
    {
        "id": 2,
        "name": "Uzdrowiciel",
        "attack": 6,
        "accuracy": 75,
        "defense": 10,
        "speed": 6,
    },
    {"id": 3, "name": "Łowca", "attack": 18, "accuracy": 90, "defense": 10, "speed": 8},
    {"id": 4, "name": "Mag", "attack": 22, "accuracy": 85, "defense": 5, "speed": 5},
    {
        "id": 5,
        "name": "Berserk",
        "attack": 20,
        "accuracy": 75,
        "defense": 15,
        "speed": 7,
    },
    {
        "id": 6,
        "name": "Kleryk",
        "attack": 10,
        "accuracy": 80,
        "defense": 15,
        "speed": 4,
    },
)


def _skill(
    id: int,
    class_id: int,
    name: str,
    description: str,
    target: str,
    power: float,
    duration: int,
    cooldown: int,
    effects: str,
) -> dict[str, Any]:
    return {
        "id": id,
        "class_id": class_id,
        "name": name,
        "description": description,
        "target": target,
        "power": float(power),
        "duration": duration,
        "cooldown": cooldown,
        "effects": effects,
    }


# --- 6.8 umiejętności klas (id 1-36) -------------------------------------------

SKILLS: tuple[dict[str, Any], ...] = (
    # Klasa 1: Tank
    _skill(1, 1, "Prowokacja", "Wydajesz bojowy okrzyk, zmuszając wszystkich pobliskich wrogów do skupienia ataków wyłącznie na tobie przez 2 tury.", "enemies", 0, 2, 4, "taunt=1"),
    _skill(2, 1, "Żelazna Bastion", "Unosisz tarczę i przyjmujesz postawę obronną, zmniejszając wszystkie otrzymywane obrażenia o 50% przez 2 tury.", "self", 0, 2, 4, "damage_taken_mult=0.50"),
    _skill(3, 1, "Uderzenie Tarczą", "Potężnie uderzasz przeciwnika tarczą, zadając niewielkie obrażenia i ogłuszając go na 1 turę.", "enemy", 0.5, 0, 3, "stun=1"),
    _skill(4, 1, "Fala Wstrząsowa", "Uderzasz bronią w ziemię, spowalniając wrogów przed sobą i generując dużą ilość zagrożenia, aby utrzymać ich uwagę.", "enemies", 0.6, 2, 4, "slow=30; aggro_chance=0.70"),
    _skill(5, 1, "Ostatni Bastion", "Gdy twoje zdrowie spadnie poniżej 20%, automatycznie zyskujesz tarczę absorbującą obrażenia równą 30% twojego maksymalnego zdrowia.", "self", 0, 0, 0, "passive=1; trigger_health_below=0.20; shield=0.30; once_per_fight=1"),
    _skill(6, 1, "Przejęcie Ciosu", "Doskakujesz do wybranego sojusznika, przejmując na siebie 100% obrażeń, które miał otrzymać przez najbliższą 1 turę.", "ally", 0, 1, 3, "redirect_damage=1.00"),
    # Klasa 2: Uzdrowiciel
    _skill(7, 2, "Potężne Uzdrowienie", "Koncentrujesz energię życiową na jednym sojuszniku, natychmiast przywracając mu ogromną ilość punktów zdrowia.", "ally", 0, 0, 3, "heal=0.70"),
    _skill(8, 2, "Kojaca Fala", "Wypuszczasz falę uzdrawiającej energii, która przywraca niewielką ilość zdrowia wszystkim sojusznikom w promieniu 10 metrów.", "allies", 0, 0, 2, "heal=0.15"),
    _skill(9, 2, "Regeneracja", "Otaczasz cel aurą natury, która stopniowo leczy go na początku każdej tury przez 3 tury.", "ally", 0, 3, 3, "hot=0.12"),
    _skill(10, 2, "Oczyszczenie", "Usuwa z wybranego sojusznika wszystkie negatywne efekty, takie jak trucizny, klątwy czy spowolnienia.", "ally", 0, 0, 3, "cleanse=1"),
    _skill(11, 2, "Bariera Życia", "Tworzysz ochronną kopułę wokół sojusznika, która pochłania obrażenia i zwiększa skuteczność leczenia otrzymywanego przez cel.", "ally", 0, 2, 4, "shield=0.25; heal_received_mult=1.25"),
    _skill(12, 2, "Przeniesienie", "Po krótkiej inkantacji przenosisz sojusznika na skraju śmierci do miasta. Ratuje to jego życie, ale nie weźmie już udziału w dalszej części wyprawy.", "ally", 0, 0, 6, "evacuate_to_town=1; once_per_fight=1"),
    # Klasa 3: Łowca
    _skill(13, 3, "Znak Łowcy", "Naznaczasz wybranego przeciwnika, sprawiając, że otrzymuje on o 25% większe obrażenia od wszystkich twoich ataków i jest widoczny nawet w ukryciu.", "enemy", 0, 3, 3, "mark_damage_taken_mult=1.25; reveals_stealth=1"),
    _skill(14, 3, "Precyzyjny Strzał", "Oddajesz mierzony strzał z łuku, zadając bardzo wysokie obrażenia pojedynczemu celowi, szczególnie skuteczne przeciwko naznaczonym wrogom.", "enemy", 2.5, 0, 3, "power_vs_marked_mult=1.30"),
    _skill(15, 3, "Grad Strzał", "Wystrzeliwujesz w powietrze salwę strzał, która spada na wskazany obszar, raniąc i spowalniając wszystkich wrogów w środku.", "enemies", 0.8, 2, 4, "slow=25"),
    _skill(16, 3, "Sidła", "Rozstawiasz ukrytą pułapkę, która unieruchamia pierwszego wroga, który w nią wejdzie, na 1 turę.", "enemy", 0, 1, 4, "trap=1; root=1; triggers_on_first_enemy_action=1"),
    _skill(17, 3, "Odskok", "Wykonujesz zwinny skok do tyłu, zrywając walkę wręcz i zwiększając swoją prędkość ruchu na 1 turę.", "self", 0, 1, 3, "speed_mult=1.50; evade_melee=1"),
    _skill(18, 3, "Zatruta Strzała", "Trafiasz wroga strzałą pokrytą jadem, zadając mu obrażenia od trucizny na koniec każdej tury przez 3 tury i osłabiając jego pancerz.", "enemy", 0.6, 3, 4, "dot=0.40; defense_reduction=20"),
    # Klasa 4: Mag
    _skill(19, 4, "Kula Ognia", "Ciskasz ognistym pociskiem, który wybucha przy kontakcie, zadając wysokie obrażenia od ognia celowi oraz pobliskim wrogom.", "enemy", 1.8, 0, 2, "splash_power=0.50; mana_cost=20"),
    _skill(20, 4, "Łańcuch Błyskawic", "Wystrzeliwujesz piorun, który uderza w głównego wroga, a następnie przeskakuje na maksymalnie 3 kolejnych przeciwników w pobliżu.", "enemy", 1.2, 0, 3, "chain_targets=3; chain_falloff=0.80; mana_cost=25"),
    _skill(21, 4, "Lodowa Nova", "Uwalniasz falę mrozu wokół siebie, zamrażając wszystkich pobliskich wrogów w miejscu na 1 turę.", "enemies", 0, 1, 5, "freeze=1; mana_cost=30"),
    _skill(22, 4, "Teleportacja", "Natychmiast przenosisz się w przestrzeni na niewielką odległość w wybranym kierunku, unikając ataków.", "self", 0, 1, 3, "evade_all_attacks=1; mana_cost=20"),
    _skill(23, 4, "Tarcza Many", "Otaczasz się barierą magiczną, która pochłania otrzymywane obrażenia kosztem twoich punktów many.", "self", 0, 2, 4, "absorb=40; mana_cost=15; mana_cost_per_10_absorbed=1"),
    _skill(24, 4, "Burza Meteorów", "Przywołujesz z nieba deszcz płonących skał na duży obszar, zadając potężne obrażenia przez 2 tury.", "enemies", 1.2, 2, 6, "repeats_each_turn=1; mana_cost=50"),
    # Klasa 5: Berserk
    _skill(25, 5, "Szał Bojowy", "Wpadasz w niekontrolowaną furię, zwiększając swoją szybkość ataku oraz zadawane obrażenia o 40%, ale otrzymując o 15% więcej obrażeń.", "self", 0, 3, 5, "damage_dealt_mult=1.40; damage_taken_mult=1.15; speed_mult=1.30"),
    _skill(26, 5, "Wir Ostrzy", "Zaczynasz wirować z bronią w rękach, zadając obrażenia wszystkim wrogom wokół siebie przez 1 turę.", "enemies", 0.7, 1, 3, ""),
    _skill(27, 5, "Krwawy Cios", "Wykonujesz brutalne cięcie, które zadaje obrażenia i przywraca ci zdrowie równe 50% zadanych ran.", "enemy", 1.3, 0, 2, "lifesteal=0.50"),
    _skill(28, 5, "Skok Furii", "Wyskakujesz wysoko w powietrze i lądujesz z impetem wśród wrogów, zadając obrażenia obszarowe i przewracając słabsze cele.", "enemies", 1, 0, 4, "knockdown_non_boss=1"),
    _skill(29, 5, "Nieposkromiony Gniew", "Im mniej masz punktów zdrowia, tym silniejsze stają się twoje ataki. Daje również odporność na ogłuszenie na 2 tury.", "self", 0, 2, 5, "stun_immunity=1; passive_damage_bonus_per_missing_health=1.00"),
    _skill(30, 5, "Egzekucja", "Potężny atak wykańczający, który zadaje podwójne obrażenia wrogom mającym mniej niż 25% punktów zdrowia.", "enemy", 1.5, 0, 4, "execute_threshold=0.25; execute_mult=2.0"),
    # Klasa 6: Kleryk
    _skill(31, 6, "Modlitwa o Witalność", "Klękasz do modlitwy, emanując świętym blaskiem, który regeneruje zdrowie całej drużyny na początku każdej tury przez 2 tury.", "allies", 0, 2, 4, "hot=0.10"),
    _skill(32, 6, "Boskie Błogosławieństwo", "Wzmacniasz sojusznika, zwiększając jego pancerz oraz odporność na magię na 4 tury.", "ally", 0, 4, 4, "defense_bonus=10; magic_resist=25"),
    _skill(33, 6, "Święty Płomień", "Spopielasz wroga promieniem światła z nieba, zadając obrażenia od światłości (szczególnie skuteczne przeciwko nieumarłym).", "enemy", 1.6, 0, 2, "undead_mult=1.50"),
    _skill(34, 6, "Oślepiający Blask", "Wywołujesz rozbłysk świętego światła, który oślepia wrogów przed tobą, zmniejszając ich celność na 2 tury.", "enemies", 0, 2, 4, "accuracy_reduction=20"),
    _skill(35, 6, "Sanktuarium", "Uświęcasz ziemię pod stopami drużyny; sojusznicy stojący w kręgu otrzymują mniej obrażeń i są wolniej wyczerpywani.", "allies", 0, 3, 5, "damage_taken_mult=0.80; psyche_loss_mult=0.70"),
    _skill(36, 6, "Boska Interwencja", "Ratujesz sojusznika przed śmiercią — przez 1 turę jego zdrowie nie może spaść poniżej 1 punktu.", "ally", 0, 1, 5, "min_health=1"),
)  # fmt: skip


# --- 4.3 szablony klas przeciwników (poziom 1) ----------------------------------
# Statystyki przeciwnika poziomu L liczy gra po stronie klienta (2.18):
#   health, attack = round(bazowa * (1 + 0.15 * (L - 1)))
#   accuracy = min(95, bazowa + 2 * (L - 1)); defense = min(60, bazowa + 2 * (L - 1))
#   speed bez zmian. Boss ma statystyki indywidualne (4.5).

ENEMY_CLASS_TEMPLATES: dict[str, dict[str, Any]] = {
    "Wojownik": {"health": 80, "attack": 14, "accuracy": 80, "defense": 15, "speed": 5, "base_xp": 100, "gold_min": 100, "gold_max": 250},
    "Łucznik": {"health": 55, "attack": 18, "accuracy": 90, "defense": 5, "speed": 8, "base_xp": 110, "gold_min": 110, "gold_max": 260},
    "Czarownik": {"health": 50, "attack": 20, "accuracy": 85, "defense": 0, "speed": 6, "base_xp": 120, "gold_min": 120, "gold_max": 280},
    "Pancerny": {"health": 120, "attack": 10, "accuracy": 70, "defense": 35, "speed": 3, "base_xp": 130, "gold_min": 130, "gold_max": 300},
    "Boss": {"base_xp": 300, "gold_min": 500, "gold_max": 900},
}  # fmt: skip


def _enemy(
    id: int,
    name: str,
    level: int,
    enemy_class: str,
    description: str,
    stats: tuple[int, int, int, int, int],
) -> dict[str, Any]:
    """Rekord przeciwnika (2.12); stats = (health, attack, accuracy, defense, speed)."""
    health, attack, accuracy, defense, speed = stats
    is_boss = enemy_class == "Boss"
    template = ENEMY_CLASS_TEMPLATES[enemy_class]
    return {
        "id": id,
        "name": name,
        "level": level,
        "enemy_class": enemy_class,
        "is_boss": is_boss,
        "slots": 2 if is_boss else 1,
        "description": description,
        "health": health,
        "attack": attack,
        "accuracy": accuracy,
        "defense": defense,
        "speed": speed,
        "base_xp": template["base_xp"],
        "gold_min": template["gold_min"],
        "gold_max": template["gold_max"],
    }


def _boss_description(
    appearance: str, history: str, arena: str, behavior: str, phase_2: str
) -> str:
    """Opis bossa (4.5) złożony z sekcji dokumentacji w jedno pole description."""
    return (
        f"Wygląd: {appearance}\n"
        f"Historia: {history}\n"
        f"Miejsce walki: {arena}\n"
        f"Zachowanie: {behavior}\n"
        f"Faza 2: {phase_2}"
    )


def _enemy_skill(
    id: int,
    enemy_id: int,
    name: str,
    description: str,
    target: str,
    power: float,
    duration: int,
    cooldown: int,
    effects: str,
) -> dict[str, Any]:
    return {
        "id": id,
        "enemy_id": enemy_id,
        "name": name,
        "description": description,
        "target": target,
        "power": float(power),
        "duration": duration,
        "cooldown": cooldown,
        "effects": effects,
    }


# --- 4.4 / 4.5 przeciwnicy ------------------------------------------------------
# Id (ZAŁOŻENIE, dokumentacja nie numeruje przeciwników): zwykli 1-10
# w kolejności z 4.4, bossowie 11-15 w kolejności z 4.5.

ENEMIES: tuple[dict[str, Any], ...] = (
    # 4.4 przeciwnicy zwykli
    _enemy(1, "Szkielet Wartownik", 1, "Wojownik", "Pradawny strażnik krypt w zardzewiałej zbroi, wciąż pilnujący korytarzy zgodnie z rozkazem sprzed wieków.", (80, 14, 80, 15, 5)),
    _enemy(2, "Zgniły Łucznik", 1, "Łucznik", "Rozkładający się trup z łukiem, którego bełty ociekają zgnilizną.", (55, 18, 90, 5, 8)),
    _enemy(3, "Goblin Włócznik", 2, "Wojownik", "Zwinny goblin z długą włócznią, atakujący zza linii towarzyszy.", (92, 16, 82, 17, 5)),
    _enemy(4, "Goblin Szaman", 2, "Czarownik", "Skrzeczący goblin w naszyjniku z kości, szepczący klątwy, które podkopują odwagę.", (57, 23, 87, 2, 6)),
    _enemy(5, "Kościany Rycerz", 3, "Pancerny", "Ciężko opancerzony szkielet w hełmie z grzebieniem, trudny do przebicia.", (156, 13, 74, 39, 3)),
    _enemy(6, "Kultysta Cienia", 3, "Czarownik", "Zakapturzony fanatyk, który odprawia mroczny rytuał wysysający odwagę drużyny.", (65, 26, 89, 4, 6)),
    _enemy(7, "Kamienny Golem", 4, "Pancerny", "Mały strażnik z granitu, powolny, ale z miażdżącym uderzeniem.", (174, 14, 76, 41, 3)),
    _enemy(8, "Gargulec Łowca", 4, "Łucznik", "Skrzydlata kamienna bestia, która spada z góry na wybraną ofiarę.", (80, 26, 95, 11, 8)),
    _enemy(9, "Piekielny Ogar", 5, "Wojownik", "Pies z żarzącą się sierścią i płonącymi kłami.", (128, 22, 88, 23, 5)),
    _enemy(10, "Demoniczny Kusiciel", 5, "Czarownik", "Smukły demon o głosie słodszym od miodu, który zatruwa umysły.", (80, 32, 93, 8, 6)),
    # 4.5 bossowie
    _enemy(11, "Grizlak, Król Szczurów", 1, "Boss", _boss_description(
        "Ogromny, zgarbiony szczurołak wielkości niedźwiedzia. Sierść ma zlepioną szlamem i zaschniętą krwią, a na głowie koronę zszytą z żeber i czaszek poprzednich ofiar. Jedno oko jest białe i martwe, drugie świeci żółtym, głodnym blaskiem.",
        "Dawniej grabarz krypt, którego zaraza zamknęła wśród zmarłych. Przetrwał, żywiąc się trupami, i z czasem stał się władcą szczurów, które czczą go jak bóstwo.",
        "Zalana cysterna pod kryptami: woda po kostki, kopce kości po bokach, ściany pełne gniazd. Z wlotów kanałów bez przerwy dobiega piszczenie.",
        "Walczy chaotycznie i z zaciekłością. Gardzi pancerzem i atakuje postać o najniższej obronie. Gdy drużyna skupia ogień na nim, wzywa rój, który łamie morale.",
        "Poniżej 50% zdrowia wpada w szał głodu: obrażenia +25%, a odnowienie Roju Szczurów jest krótsze o 1 turę.",
    ), (300, 18, 85, 20, 5)),
    _enemy(12, "Wódz Krwawy Kieł", 2, "Boss", _boss_description(
        "Potężny goblin wielkości dorosłego człowieka w pancerzu z przetopionych tarcz i hełmie z rogami jelenia. U pasa wiszą mu zęby pokonanych wrogów, a w rękach trzyma dwuręczny topór z poszczerbionym ostrzem.",
        "Zjednoczył pokłócone plemiona goblinów obietnicą łupów i krwi. Każdy, kto go zawiedzie, kończy jako ozdoba jego pasa.",
        "Obóz wojenny w wielkiej jaskini: ogniska, wbite w ziemię włócznie z trofeami, sterta łupów i zbite z desek podwyższenie, z którego wódz wydaje rozkazy.",
        "Dowodzi z przodu i nie ucieka. Wzmacnia towarzyszy rozkazem natarcia, a swój topór kieruje w postać o najwyższej obronie, by rozbić jej pancerz. Okrzykiem wojny łamie psychikę drużyny.",
        "Przy 50% zdrowia wzywa posiłki: raz na walkę, jeśli któryś towarzysz poległ, w jego miejsce staje nowy Goblin Włócznik.",
    ), (375, 21, 87, 23, 5)),
    _enemy(13, "Ilvara, Nekromantka", 3, "Boss", _boss_description(
        "Wysoka, wychudzona kobieta w szatach z pajęczyny i czarnego jedwabiu. Skóra przypomina pergamin, a oczy świecą zielenią gnijącego mchu. Wokół niej unoszą się strzępy duchów, szepczące imiona zmarłych.",
        "Dawna arcykapłanka, która próbowała przywrócić do życia zmarłego męża i oddała za to własną duszę. Teraz wskrzesza poległych, szukając w ich ustach jednego głosu.",
        "Mauzoleum o sklepieniu pokrytym freskami. W niszach stoją kamienne sarkofagi, a ich wieka same się odsuwają, gdy Ilvara kogoś woła.",
        "Trzyma się z tyłu i ukrywa za towarzyszami. Wskrzesza polegle sługi, a Lamentem Wdowy rozbija psychikę drużyny. Zabicie jej szybko jest kluczowe, bo walka toczy się coraz trudniej, gdy sługi wracają.",
        "Przy 50% zdrowia tworzy Pieczęć Wdowy: raz na walkę zyskuje tarczę równą 30% maksymalnego zdrowia, a odnowienie Dotyku Grobu spada do 2 tur.",
    ), (450, 24, 89, 26, 6)),
    _enemy(14, "Garrok, Strażnik Bramy", 4, "Boss", _boss_description(
        "Kolos z czarnego granitu wysokości trzech ludzi. W piersi pulsuje czerwony kryształ, a z pęknięć w skale sączy się żar. Zamiast twarzy ma gładką maskę pokrytą runami.",
        "Stworzony przez dawno zapomnianych kapłanów, by strzec Bramy Zgliszcz. Nigdy nie spał, nie jadł i nie zapomniał rozkazu: nikt nie przejdzie.",
        "Sala bramy: ogromne kamienne wrota z wyrytymi ostrzeżeniami, popękana podłoga i okruchy skały spadające po każdym jego kroku.",
        "Powolny, ale miażdżący. Kamienną Skórą zamyka się, gdy drużyna go przytłacza. Trzęsienie Ziemi ogłusza wszystkich co 5 tur, więc opłaca się przygotować odporność na ogłuszenie albo wyleczyć drużynę przed uderzeniem.",
        "Przy 50% zdrowia pęka jego rdzeń: obrona -10 punktów procentowych, ale obrażenia +20% i szybkość +2.",
    ), (525, 27, 91, 29, 4)),
    _enemy(15, "Morvath, Pan Otchłani", 5, "Boss", _boss_description(
        "Smukła, dwumetrowa postać o skórze czarnej jak smoła i rogach z rozżarzonego szkła. Zamiast cienia ciągnie za sobą falę ciemności, a jego głos słychać w głowie, nie w uszach.",
        "Demon, który przekupywał dusze obietnicami. Tych, których nie zdobył paktem, łamie szeptem. Mówi się, że zna największy lęk każdego, kto stanie mu na drodze.",
        "Krąg z ognia i obsydianu zawieszony nad pustką. W ciemności unoszą się odbicia twarzy drużyny, które powtarzają jej własne obawy.",
        "Gra na psychice: Uścisk Szaleństwa zbija psychikę jednej postaci, aż ta zacznie zadawać ogromne obrażenia, ale rzadko trafiać. Ogniem Otchłani pali całą drużynę, a Paktem Krwi leczy się z zadanych ran.",
        "Przy 50% zdrowia przyjmuje Formę Otchłani: obrażenia +30%, a każdy jego atak dodatkowo odbiera 5 psychiki trafionej postaci.",
    ), (600, 30, 93, 32, 7)),
)  # fmt: skip


# Umiejętności przeciwników. Id (ZAŁOŻENIE): 1-10 zwykli (po jednej),
# 11-25 bossowie (po trzy). Atak podstawowy (target=enemy, power 1.0, bez
# odnowienia) to reguła gry i nie jest tu zapisany (2.12).
# target "enemies_allies" = sojusznicy bossa (uwaga pod 4.5).

ENEMY_SKILLS: tuple[dict[str, Any], ...] = (
    _enemy_skill(1, 1, "Cios Zardzewiałym Mieczem", "Mocne cięcie zardzewiałym ostrzem.", "enemy", 1.2, 0, 2, ""),
    _enemy_skill(2, 2, "Zatruty Bełt", "Strzał zatrutym bełtem, który truje ofiarę przez 3 tury.", "enemy", 0.8, 3, 3, "dot=0.30"),
    _enemy_skill(3, 3, "Pchnięcie Włócznią", "Pchnięcie, które przebija część pancerza.", "enemy", 1.3, 0, 2, "ignore_defense=0.30"),
    _enemy_skill(4, 4, "Szept Szaleństwa", "Złowieszczy szept, który odbiera psychikę wybranej postaci.", "enemy", 0, 0, 3, "psyche_damage=12"),
    _enemy_skill(5, 5, "Pancerna Pozycja", "Rycerz zasłania się tarczą, zwiększając swój pancerz na 2 tury.", "self", 0, 2, 4, "defense_bonus=20"),
    _enemy_skill(6, 6, "Mroczny Rytuał", "Rytuał, który rani i odbiera psychikę całej drużynie.", "enemies", 0.5, 0, 4, "psyche_damage=10"),
    _enemy_skill(7, 7, "Kamienne Uderzenie", "Potężny cios pięścią, który ogłusza cel na 1 turę.", "enemy", 1.5, 0, 4, "stun=1"),
    _enemy_skill(8, 8, "Nurkowanie", "Atak z powietrza, który ignoruje prowokację.", "enemy", 1.6, 0, 3, "ignore_taunt=1"),
    _enemy_skill(9, 9, "Płomienne Kły", "Ugryzienie, które podpala ofiarę na 2 tury.", "enemy", 1.4, 2, 3, "dot=0.40"),
    _enemy_skill(10, 10, "Pocałunek Otchłani", "Dotyk, który rani i silnie odbiera psychikę jednej postaci.", "enemy", 1, 0, 3, "psyche_damage=20"),
    # Grizlak, Król Szczurów
    _enemy_skill(11, 11, "Zaraźliwe Ugryzienie", "Gryzie wybraną postać; rana jątrzy się przez 3 tury.", "enemy", 1.2, 3, 3, "dot=0.30"),
    _enemy_skill(12, 11, "Rój Szczurów", "Wzywa rój, który ogryza całą drużynę i odbiera jej odwagę.", "enemies", 0.5, 0, 4, "psyche_damage=8"),
    _enemy_skill(13, 11, "Królewski Ryk", "Ryk dodaje mu sił na 2 tury.", "self", 0, 2, 5, "damage_dealt_mult=1.30"),
    # Wódz Krwawy Kieł
    _enemy_skill(14, 12, "Rozkaz Natarcia", "Wódz wydaje rozkaz, który wzmacnia ataki wszystkich jego towarzyszy na 2 tury.", "enemies_allies", 0, 2, 5, "ally_damage_dealt_mult=1.25"),
    _enemy_skill(15, 12, "Miażdżący Topór", "Potężny zamach, który rozcina pancerz celu na 2 tury.", "enemy", 1.8, 2, 3, "defense_reduction=20; prefers_highest_defense=1"),
    _enemy_skill(16, 12, "Krzyk Wojny", "Przerażający krzyk, który odbiera odwagę całej drużynie.", "enemies", 0, 0, 4, "psyche_damage=10"),
    # Ilvara, Nekromantka
    _enemy_skill(17, 13, "Dotyk Grobu", "Zimny dotyk, który rani i leczy ją o połowę zadanych obrażeń.", "enemy", 1.5, 0, 3, "lifesteal=0.50"),
    _enemy_skill(18, 13, "Wezwanie Zmarłych", "Wskrzesza poległego przeciwnika zwykłego z połową zdrowia.", "enemies_allies", 0, 0, 5, "revive_ally_health=0.50"),
    _enemy_skill(19, 13, "Lament Wdowy", "Lament, który ściska serca całej drużyny.", "enemies", 0, 0, 4, "psyche_damage=15"),
    # Garrok, Strażnik Bramy
    _enemy_skill(20, 14, "Trzęsienie Ziemi", "Uderzenie w ziemię, które rani i ogłusza całą drużynę.", "enemies", 0.9, 0, 5, "stun=1"),
    _enemy_skill(21, 14, "Kamienna Skóra", "Granit twardnieje i zwiększa pancerz na 3 tury.", "self", 0, 3, 5, "defense_bonus=25"),
    _enemy_skill(22, 14, "Głaz Zagłady", "Rzut ogromnym głazem w jedną postać.", "enemy", 2.4, 0, 3, ""),
    # Morvath, Pan Otchłani
    _enemy_skill(23, 15, "Ogień Otchłani", "Fala czarnego ognia, która podpala całą drużynę na 2 tury.", "enemies", 1, 2, 4, "dot=0.30"),
    _enemy_skill(24, 15, "Uścisk Szaleństwa", "Mroczny uścisk, który rani i silnie odbiera psychikę jednej postaci.", "enemy", 0.8, 0, 3, "psyche_damage=25"),
    _enemy_skill(25, 15, "Pakt Krwi", "Leczy go o 25% zadanych w tej turze obrażeń.", "self", 0, 1, 4, "lifesteal=0.25"),
)  # fmt: skip


# --- 4.6 artefakty (id 1-12) ----------------------------------------------------

ARTIFACT_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {"id": 1, "name": "Amulet Strażnika Krypt", "description": "Zimny amulet zdjęty z szyi dawnego wartownika. Daje nosicielowi poczucie bezpieczeństwa.", "effects": "defense_bonus=8"},
    {"id": 2, "name": "Pierścień Cienia", "description": "Czarny pierścień, który wyostrza wzrok i dłoń.", "effects": "accuracy_bonus=8"},
    {"id": 3, "name": "Krwawy Kieł", "description": "Wyszczerbiony kieł wodza, który budzi w nosicielu żądzę walki, ale odsłania go na ciosy.", "effects": "damage_dealt_mult=1.15; damage_taken_mult=1.10"},
    {"id": 4, "name": "Lampa Spokojnego Światła", "description": "Mała lampa, której blask koi nerwy po każdej bitwie.", "effects": "psyche_per_fight=+8"},
    {"id": 5, "name": "Różaniec Cierpliwych", "description": "Drewniane paciorki, które pomagają zachować zimną krew.", "effects": "psyche_loss_mult=0.70"},
    {"id": 6, "name": "Żelazne Serce", "description": "Kawałek metalu bijący w rytm serca nosiciela; goi drobne rany po każdej walce.", "effects": "health_per_fight=+5"},
    {"id": 7, "name": "Kamień Szybkości", "description": "Lekki kamień, od którego nosiciel porusza się żwawiej.", "effects": "speed_bonus=2"},
    {"id": 8, "name": "Księga Zakazanych Szeptów", "description": "Zakazana księga zwiększa siłę ciosów, ale każdy jej odczyt kosztuje spokój umysłu.", "effects": "damage_dealt_mult=1.25; psyche_per_fight=-5"},
    {"id": 9, "name": "Zwierciadło Mściciela", "description": "Lustro, które odbija część otrzymanych ciosów w napastnika.", "effects": "reflect_damage=0.10"},
    {"id": 10, "name": "Talizman Szczęścia", "description": "Złota moneta przynosząca fortunę całej drużynie na wyprawie.", "effects": "party_gold_mult=1.10"},
    {"id": 11, "name": "Zegar Wiedzy", "description": "Stary zegar, który przyspiesza naukę z każdej bitwy.", "effects": "xp_mult=1.10"},
    {"id": 12, "name": "Amulet Ostatniej Szansy", "description": "Raz na walkę chroni nosiciela przed śmiertelnym ciosem zdrowia.", "effects": "min_health=1; once_per_fight=1"},
)  # fmt: skip


# --- 4.7 przedmioty (id 1-11, siatka 8x12) --------------------------------------

ITEM_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {"id": 1, "name": "Mała Mikstura Zdrowia", "description": "Mała fiolka czerwonego płynu.", "shape": ((0, 0),), "effect": "heal_health=30; target=character"},
    {"id": 2, "name": "Duża Mikstura Zdrowia", "description": "Wysoka butelka mocnej mikstury.", "shape": ((0, 0), (0, 1)), "effect": "heal_health=70; target=character"},
    {"id": 3, "name": "Bandaż", "description": "Zwój czystego płótna do opatrywania ran.", "shape": ((0, 0), (1, 0)), "effect": "heal_health=20; target=character"},
    {"id": 4, "name": "Tonik Spokoju", "description": "Mała fiolka ziołowego toniku.", "shape": ((0, 0),), "effect": "heal_psyche=25; target=character"},
    {"id": 5, "name": "Eliksir Odwagi", "description": "Wysoka butelka złotego eliksiru.", "shape": ((0, 0), (0, 1)), "effect": "heal_psyche=50; target=character"},
    {"id": 6, "name": "Zwój Oczyszczenia", "description": "Zwój z zaklęciem, które usuwa klątwy i trucizny.", "shape": ((0, 0), (1, 0)), "effect": "cleanse=1; target=character; in_combat=1"},
    {"id": 7, "name": "Zwój Tarczy", "description": "Zwój z zaklęciem ochronnym.", "shape": ((0, 0), (1, 0)), "effect": "shield=0.20; duration=2; target=character; in_combat=1"},
    {"id": 8, "name": "Bomba Alchemiczna", "description": "Gliniana kula wypełniona wybuchową mieszanką.", "shape": ((0, 0), (1, 0), (0, 1)), "effect": "damage_all_enemies=40; in_combat=1"},
    {"id": 9, "name": "Apteczka Polowa", "description": "Duża skrzynka z opatrunkami dla całej drużyny.", "shape": ((0, 0), (1, 0), (0, 1), (1, 1)), "effect": "heal_health_party=25"},
    {"id": 10, "name": "Przenośny Ołtarz", "description": "Składany ołtarz dający drużynie chwilę wytchnienia.", "shape": ((0, 0), (1, 0), (2, 0), (1, 1)), "effect": "heal_psyche_party=30"},
    {"id": 11, "name": "Kryształowa Fiolka", "description": "Rzadki kryształ z uzdrawiającym płynem w środku.", "shape": ((1, 0), (2, 0), (0, 1), (1, 1)), "effect": "heal_health=60; heal_psyche=20; target=character"},
)  # fmt: skip
