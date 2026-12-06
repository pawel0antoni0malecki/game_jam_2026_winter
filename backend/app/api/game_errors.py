"""Zamiana wyjątków gry (GameError) na odpowiedzi HTTP.

Jeden handler dla całej aplikacji, więc endpointy nie potrzebują try/except.
Odpowiedź: {"detail": "<komunikat>", "code": "<nazwa wyjątku>"}; klient może
rozpoznawać błąd po "code" niezależnie od treści komunikatu.
"""

from fastapi import Request, status
from fastapi.responses import JSONResponse

from app.sqlmodule.exceptions import (
    AlreadyExistsError,
    DuplicateRequestError,
    ExpeditionActiveError,
    GameError,
    GameValidationError,
    NoActiveExpeditionError,
    NotFoundError,
)

# Kolejność ma znaczenie: pierwsza pasująca klasa wygrywa.
GAME_ERROR_STATUS: tuple[tuple[type[GameError], int], ...] = (
    (NotFoundError, status.HTTP_404_NOT_FOUND),
    (AlreadyExistsError, status.HTTP_409_CONFLICT),
    (DuplicateRequestError, status.HTTP_409_CONFLICT),
    (ExpeditionActiveError, status.HTTP_409_CONFLICT),
    (NoActiveExpeditionError, status.HTTP_409_CONFLICT),
    (GameValidationError, status.HTTP_422_UNPROCESSABLE_CONTENT),
)
# Pozostałe (za mało złota, pełna lista, zły ruch, maks. poziom...): 400.
DEFAULT_GAME_ERROR_STATUS = status.HTTP_400_BAD_REQUEST


def status_for(exc: GameError) -> int:
    for error_type, code in GAME_ERROR_STATUS:
        if isinstance(exc, error_type):
            return code
    return DEFAULT_GAME_ERROR_STATUS


async def game_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, GameError)
    return JSONResponse(
        status_code=status_for(exc),
        content={"detail": str(exc), "code": type(exc).__name__},
    )
