"""Wyjątki modułu sqlmodule (3.16)."""


class GameError(Exception):
    """Wspólna klasa bazowa wyjątków gry (2.2)."""


class NotFoundError(GameError):
    """Obiekt nie istnieje albo nie należy do gracza."""


class AlreadyExistsError(GameError):
    """Obiekt już istnieje (np. profil gracza)."""


class ListFullError(GameError):
    """Docelowa lista jest pełna albo miejsce jest zajęte."""


class InvalidMoveError(GameError):
    """Niedozwolona operacja (np. przeniesienie między listami)."""


class InvalidPlacementError(GameError):
    """Przedmiot nie mieści się w siatce ekwipunku albo koliduje z innym."""


class InsufficientGoldError(GameError):
    """Gracz ma za mało złota."""


class MaxUpgradeLevelError(GameError):
    """Osiągnięto maksymalny poziom ulepszenia."""


class NoNamesAvailableError(GameError):
    """Pula imion postaci gracza jest pusta."""


class ArtifactAlreadyEquippedError(GameError):
    """Artefakt jest już założony innej postaci."""


class ArtifactSlotTakenError(GameError):
    """Postać ma już założony artefakt."""


class InsufficientManaError(GameError):
    """Postać ma za mało many."""


class ExpeditionActiveError(GameError):
    """Akcja miejska podczas aktywnej wyprawy albo drugi start wyprawy."""


class NoActiveExpeditionError(GameError):
    """Funkcja wyprawy bez aktywnej wyprawy (np. drugie zakończenie)."""


class DuplicateRequestError(GameError):
    """Powtórzone żądanie (np. nagrody za tę samą walkę)."""


class GameValidationError(GameError, ValueError):
    """Niepoprawny argument (zakres, format, nieznana wartość).

    Dziedziczy po ValueError, żeby kod łapiący ValueError nadal działał,
    ale endpointy zamieniają na 422 tylko ten typ, a nie każdy ValueError.
    """
