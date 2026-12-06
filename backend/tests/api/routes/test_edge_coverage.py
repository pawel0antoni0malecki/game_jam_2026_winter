"""Pilnuje, żeby każdy endpoint gry miał co najmniej 7 testów granicznych.

Osobno liczy przypadki z tabel (własne dla endpointu) i przypadki wspólne
(test_edge_auth.py: token, uprawnienia, złe id, zła treść). Każdy endpoint
musi mieć co najmniej 7 jednych i drugich, więc nowy endpoint bez własnej
tabeli przypadków zatrzyma testy.
"""

from collections import Counter

from tests.api.routes import (
    test_edge_admin,
    test_edge_arena,
    test_edge_expedition,
    test_edge_game,
)
from tests.api.routes.test_edge_auth import OPERATIONS, generic_counts

MIN_PER_ENDPOINT = 7


def specific_counts() -> Counter[str]:
    return Counter(
        case.endpoint
        for module in (
            test_edge_game,
            test_edge_expedition,
            test_edge_admin,
            test_edge_arena,
        )
        for case in module.CASES
    )


def test_every_case_targets_existing_endpoint() -> None:
    existing = {op.endpoint for op in OPERATIONS}
    unknown = set(specific_counts()) - existing
    assert not unknown, f"Przypadki dla nieistniejących endpointów: {sorted(unknown)}"


def test_every_endpoint_has_own_edge_cases() -> None:
    specific = specific_counts()
    too_few = {
        op.endpoint: specific[op.endpoint]
        for op in OPERATIONS
        if specific[op.endpoint] < MIN_PER_ENDPOINT
    }
    assert not too_few, f"Za mało przypadków specyficznych: {too_few}"


def test_every_endpoint_has_generic_edge_cases() -> None:
    generic = generic_counts()
    assert all(n >= MIN_PER_ENDPOINT for n in generic.values()), generic
