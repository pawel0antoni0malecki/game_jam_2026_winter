# Wrogowie

Wyciągnięte z `backend/app/sqlmodule/seed_data.py` (ENEMIES, ENEMY_SKILLS). Wrogów nie ma w bazie danych.

Statystyki: zdrowie / atak / celność / obrona / szybkość.

## Przeciwnicy zwykli

### 1. Szkielet Wartownik

Poziom 1 · Wojownik · zajmuje pól: 1 · statystyki 80 / 14 / 80 / 15 / 5 · XP 100 · złoto 100–250

Pradawny strażnik krypt w zardzewiałej zbroi, wciąż pilnujący korytarzy zgodnie z rozkazem sprzed wieków.

Umiejętności:

- **Cios Zardzewiałym Mieczem** (jedna postać, moc 1.2, czas 0, odnowienie 2): Mocne cięcie zardzewiałym ostrzem.

### 2. Zgniły Łucznik

Poziom 1 · Łucznik · zajmuje pól: 1 · statystyki 55 / 18 / 90 / 5 / 8 · XP 110 · złoto 110–260

Rozkładający się trup z łukiem, którego bełty ociekają zgnilizną.

Umiejętności:

- **Zatruty Bełt** (jedna postać, moc 0.8, czas 3, odnowienie 3, dot=0.30): Strzał zatrutym bełtem, który truje ofiarę przez 3 tury.

### 3. Goblin Włócznik

Poziom 2 · Wojownik · zajmuje pól: 1 · statystyki 92 / 16 / 82 / 17 / 5 · XP 100 · złoto 100–250

Zwinny goblin z długą włócznią, atakujący zza linii towarzyszy.

Umiejętności:

- **Pchnięcie Włócznią** (jedna postać, moc 1.3, czas 0, odnowienie 2, ignore_defense=0.30): Pchnięcie, które przebija część pancerza.

### 4. Goblin Szaman

Poziom 2 · Czarownik · zajmuje pól: 1 · statystyki 57 / 23 / 87 / 2 / 6 · XP 120 · złoto 120–280

Skrzeczący goblin w naszyjniku z kości, szepczący klątwy, które podkopują odwagę.

Umiejętności:

- **Szept Szaleństwa** (jedna postać, moc 0.0, czas 0, odnowienie 3, psyche_damage=12): Złowieszczy szept, który odbiera psychikę wybranej postaci.

### 5. Kościany Rycerz

Poziom 3 · Pancerny · zajmuje pól: 1 · statystyki 156 / 13 / 74 / 39 / 3 · XP 130 · złoto 130–300

Ciężko opancerzony szkielet w hełmie z grzebieniem, trudny do przebicia.

Umiejętności:

- **Pancerna Pozycja** (siebie, moc 0.0, czas 2, odnowienie 4, defense_bonus=20): Rycerz zasłania się tarczą, zwiększając swój pancerz na 2 tury.

### 6. Kultysta Cienia

Poziom 3 · Czarownik · zajmuje pól: 1 · statystyki 65 / 26 / 89 / 4 / 6 · XP 120 · złoto 120–280

Zakapturzony fanatyk, który odprawia mroczny rytuał wysysający odwagę drużyny.

Umiejętności:

- **Mroczny Rytuał** (cała drużyna, moc 0.5, czas 0, odnowienie 4, psyche_damage=10): Rytuał, który rani i odbiera psychikę całej drużynie.

### 7. Kamienny Golem

Poziom 4 · Pancerny · zajmuje pól: 1 · statystyki 174 / 14 / 76 / 41 / 3 · XP 130 · złoto 130–300

Mały strażnik z granitu, powolny, ale z miażdżącym uderzeniem.

Umiejętności:

- **Kamienne Uderzenie** (jedna postać, moc 1.5, czas 0, odnowienie 4, stun=1): Potężny cios pięścią, który ogłusza cel na 1 turę.

### 8. Gargulec Łowca

Poziom 4 · Łucznik · zajmuje pól: 1 · statystyki 80 / 26 / 95 / 11 / 8 · XP 110 · złoto 110–260

Skrzydlata kamienna bestia, która spada z góry na wybraną ofiarę.

Umiejętności:

- **Nurkowanie** (jedna postać, moc 1.6, czas 0, odnowienie 3, ignore_taunt=1): Atak z powietrza, który ignoruje prowokację.

### 9. Piekielny Ogar

Poziom 5 · Wojownik · zajmuje pól: 1 · statystyki 128 / 22 / 88 / 23 / 5 · XP 100 · złoto 100–250

Pies z żarzącą się sierścią i płonącymi kłami.

Umiejętności:

- **Płomienne Kły** (jedna postać, moc 1.4, czas 2, odnowienie 3, dot=0.40): Ugryzienie, które podpala ofiarę na 2 tury.

### 10. Demoniczny Kusiciel

Poziom 5 · Czarownik · zajmuje pól: 1 · statystyki 80 / 32 / 93 / 8 / 6 · XP 120 · złoto 120–280

Smukły demon o głosie słodszym od miodu, który zatruwa umysły.

Umiejętności:

- **Pocałunek Otchłani** (jedna postać, moc 1.0, czas 0, odnowienie 3, psyche_damage=20): Dotyk, który rani i silnie odbiera psychikę jednej postaci.

## Bossowie

### 11. Grizlak, Król Szczurów

Poziom 1 · Boss · zajmuje pól: 2 · statystyki 300 / 18 / 85 / 20 / 5 · XP 300 · złoto 500–900

- **Wygląd:** Ogromny, zgarbiony szczurołak wielkości niedźwiedzia. Sierść ma zlepioną szlamem i zaschniętą krwią, a na głowie koronę zszytą z żeber i czaszek poprzednich ofiar. Jedno oko jest białe i martwe, drugie świeci żółtym, głodnym blaskiem.
- **Historia:** Dawniej grabarz krypt, którego zaraza zamknęła wśród zmarłych. Przetrwał, żywiąc się trupami, i z czasem stał się władcą szczurów, które czczą go jak bóstwo.
- **Miejsce walki:** Zalana cysterna pod kryptami: woda po kostki, kopce kości po bokach, ściany pełne gniazd. Z wlotów kanałów bez przerwy dobiega piszczenie.
- **Zachowanie:** Walczy chaotycznie i z zaciekłością. Gardzi pancerzem i atakuje postać o najniższej obronie. Gdy drużyna skupia ogień na nim, wzywa rój, który łamie morale.
- **Faza 2:** Poniżej 50% zdrowia wpada w szał głodu: obrażenia +25%, a odnowienie Roju Szczurów jest krótsze o 1 turę.

Umiejętności:

- **Zaraźliwe Ugryzienie** (jedna postać, moc 1.2, czas 3, odnowienie 3, dot=0.30): Gryzie wybraną postać; rana jątrzy się przez 3 tury.
- **Rój Szczurów** (cała drużyna, moc 0.5, czas 0, odnowienie 4, psyche_damage=8): Wzywa rój, który ogryza całą drużynę i odbiera jej odwagę.
- **Królewski Ryk** (siebie, moc 0.0, czas 2, odnowienie 5, damage_dealt_mult=1.30): Ryk dodaje mu sił na 2 tury.

### 12. Wódz Krwawy Kieł

Poziom 2 · Boss · zajmuje pól: 2 · statystyki 375 / 21 / 87 / 23 / 5 · XP 300 · złoto 500–900

- **Wygląd:** Potężny goblin wielkości dorosłego człowieka w pancerzu z przetopionych tarcz i hełmie z rogami jelenia. U pasa wiszą mu zęby pokonanych wrogów, a w rękach trzyma dwuręczny topór z poszczerbionym ostrzem.
- **Historia:** Zjednoczył pokłócone plemiona goblinów obietnicą łupów i krwi. Każdy, kto go zawiedzie, kończy jako ozdoba jego pasa.
- **Miejsce walki:** Obóz wojenny w wielkiej jaskini: ogniska, wbite w ziemię włócznie z trofeami, sterta łupów i zbite z desek podwyższenie, z którego wódz wydaje rozkazy.
- **Zachowanie:** Dowodzi z przodu i nie ucieka. Wzmacnia towarzyszy rozkazem natarcia, a swój topór kieruje w postać o najwyższej obronie, by rozbić jej pancerz. Okrzykiem wojny łamie psychikę drużyny.
- **Faza 2:** Przy 50% zdrowia wzywa posiłki: raz na walkę, jeśli któryś towarzysz poległ, w jego miejsce staje nowy Goblin Włócznik.

Umiejętności:

- **Rozkaz Natarcia** (swoi towarzysze, moc 0.0, czas 2, odnowienie 5, ally_damage_dealt_mult=1.25): Wódz wydaje rozkaz, który wzmacnia ataki wszystkich jego towarzyszy na 2 tury.
- **Miażdżący Topór** (jedna postać, moc 1.8, czas 2, odnowienie 3, defense_reduction=20; prefers_highest_defense=1): Potężny zamach, który rozcina pancerz celu na 2 tury.
- **Krzyk Wojny** (cała drużyna, moc 0.0, czas 0, odnowienie 4, psyche_damage=10): Przerażający krzyk, który odbiera odwagę całej drużynie.

### 13. Ilvara, Nekromantka

Poziom 3 · Boss · zajmuje pól: 2 · statystyki 450 / 24 / 89 / 26 / 6 · XP 300 · złoto 500–900

- **Wygląd:** Wysoka, wychudzona kobieta w szatach z pajęczyny i czarnego jedwabiu. Skóra przypomina pergamin, a oczy świecą zielenią gnijącego mchu. Wokół niej unoszą się strzępy duchów, szepczące imiona zmarłych.
- **Historia:** Dawna arcykapłanka, która próbowała przywrócić do życia zmarłego męża i oddała za to własną duszę. Teraz wskrzesza poległych, szukając w ich ustach jednego głosu.
- **Miejsce walki:** Mauzoleum o sklepieniu pokrytym freskami. W niszach stoją kamienne sarkofagi, a ich wieka same się odsuwają, gdy Ilvara kogoś woła.
- **Zachowanie:** Trzyma się z tyłu i ukrywa za towarzyszami. Wskrzesza polegle sługi, a Lamentem Wdowy rozbija psychikę drużyny. Zabicie jej szybko jest kluczowe, bo walka toczy się coraz trudniej, gdy sługi wracają.
- **Faza 2:** Przy 50% zdrowia tworzy Pieczęć Wdowy: raz na walkę zyskuje tarczę równą 30% maksymalnego zdrowia, a odnowienie Dotyku Grobu spada do 2 tur.

Umiejętności:

- **Dotyk Grobu** (jedna postać, moc 1.5, czas 0, odnowienie 3, lifesteal=0.50): Zimny dotyk, który rani i leczy ją o połowę zadanych obrażeń.
- **Wezwanie Zmarłych** (swoi towarzysze, moc 0.0, czas 0, odnowienie 5, revive_ally_health=0.50): Wskrzesza poległego przeciwnika zwykłego z połową zdrowia.
- **Lament Wdowy** (cała drużyna, moc 0.0, czas 0, odnowienie 4, psyche_damage=15): Lament, który ściska serca całej drużyny.

### 14. Garrok, Strażnik Bramy

Poziom 4 · Boss · zajmuje pól: 2 · statystyki 525 / 27 / 91 / 29 / 4 · XP 300 · złoto 500–900

- **Wygląd:** Kolos z czarnego granitu wysokości trzech ludzi. W piersi pulsuje czerwony kryształ, a z pęknięć w skale sączy się żar. Zamiast twarzy ma gładką maskę pokrytą runami.
- **Historia:** Stworzony przez dawno zapomnianych kapłanów, by strzec Bramy Zgliszcz. Nigdy nie spał, nie jadł i nie zapomniał rozkazu: nikt nie przejdzie.
- **Miejsce walki:** Sala bramy: ogromne kamienne wrota z wyrytymi ostrzeżeniami, popękana podłoga i okruchy skały spadające po każdym jego kroku.
- **Zachowanie:** Powolny, ale miażdżący. Kamienną Skórą zamyka się, gdy drużyna go przytłacza. Trzęsienie Ziemi ogłusza wszystkich co 5 tur, więc opłaca się przygotować odporność na ogłuszenie albo wyleczyć drużynę przed uderzeniem.
- **Faza 2:** Przy 50% zdrowia pęka jego rdzeń: obrona -10 punktów procentowych, ale obrażenia +20% i szybkość +2.

Umiejętności:

- **Trzęsienie Ziemi** (cała drużyna, moc 0.9, czas 0, odnowienie 5, stun=1): Uderzenie w ziemię, które rani i ogłusza całą drużynę.
- **Kamienna Skóra** (siebie, moc 0.0, czas 3, odnowienie 5, defense_bonus=25): Granit twardnieje i zwiększa pancerz na 3 tury.
- **Głaz Zagłady** (jedna postać, moc 2.4, czas 0, odnowienie 3): Rzut ogromnym głazem w jedną postać.

### 15. Morvath, Pan Otchłani

Poziom 5 · Boss · zajmuje pól: 2 · statystyki 600 / 30 / 93 / 32 / 7 · XP 300 · złoto 500–900

- **Wygląd:** Smukła, dwumetrowa postać o skórze czarnej jak smoła i rogach z rozżarzonego szkła. Zamiast cienia ciągnie za sobą falę ciemności, a jego głos słychać w głowie, nie w uszach.
- **Historia:** Demon, który przekupywał dusze obietnicami. Tych, których nie zdobył paktem, łamie szeptem. Mówi się, że zna największy lęk każdego, kto stanie mu na drodze.
- **Miejsce walki:** Krąg z ognia i obsydianu zawieszony nad pustką. W ciemności unoszą się odbicia twarzy drużyny, które powtarzają jej własne obawy.
- **Zachowanie:** Gra na psychice: Uścisk Szaleństwa zbija psychikę jednej postaci, aż ta zacznie zadawać ogromne obrażenia, ale rzadko trafiać. Ogniem Otchłani pali całą drużynę, a Paktem Krwi leczy się z zadanych ran.
- **Faza 2:** Przy 50% zdrowia przyjmuje Formę Otchłani: obrażenia +30%, a każdy jego atak dodatkowo odbiera 5 psychiki trafionej postaci.

Umiejętności:

- **Ogień Otchłani** (cała drużyna, moc 1.0, czas 2, odnowienie 4, dot=0.30): Fala czarnego ognia, która podpala całą drużynę na 2 tury.
- **Uścisk Szaleństwa** (jedna postać, moc 0.8, czas 0, odnowienie 3, psyche_damage=25): Mroczny uścisk, który rani i silnie odbiera psychikę jednej postaci.
- **Pakt Krwi** (siebie, moc 0.0, czas 1, odnowienie 4, lifesteal=0.25): Leczy go o 25% zadanych w tej turze obrażeń.

