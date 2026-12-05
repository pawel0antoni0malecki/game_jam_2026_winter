"""Pula imion postaci (2.9).

Źródło: SSA (Social Security Administration), tabela "Top Names Over the Last
100 Years" (urodzenia 1926-2025, stan danych: marzec 2026),
https://www.ssa.gov/oact/babynames/decades/century.html
Kolejność = ranking. 100 najpopularniejszych imion męskich.
"""

from collections.abc import Iterable

NAMES: tuple[str, ...] = (
    # 1-10
    "James", "Michael", "John", "Robert", "David", "William", "Richard", "Joseph", "Thomas", "Christopher",
    # 11-20
    "Charles", "Daniel", "Matthew", "Anthony", "Mark", "Steven", "Andrew", "Donald", "Joshua", "Paul",
    # 21-30
    "Kevin", "Kenneth", "Brian", "Timothy", "Ronald", "Jason", "George", "Edward", "Jeffrey", "Jacob",
    # 31-40
    "Ryan", "Nicholas", "Gary", "Eric", "Jonathan", "Stephen", "Larry", "Justin", "Benjamin", "Scott",
    # 41-50
    "Brandon", "Samuel", "Alexander", "Gregory", "Patrick", "Jack", "Frank", "Raymond", "Dennis", "Aaron",
    # 51-60
    "Tyler", "Jerry", "Jose", "Nathan", "Adam", "Henry", "Zachary", "Douglas", "Peter", "Noah",
    # 61-70
    "Ethan", "Kyle", "Christian", "Jeremy", "Austin", "Keith", "Sean", "Terry", "Roger", "Dylan",
    # 71-80
    "Walter", "Gerald", "Jordan", "Gabriel", "Carl", "Bryan", "Jesse", "Logan", "Lawrence", "Elijah",
    # 81-90
    "Arthur", "Bruce", "Harold", "Billy", "Liam", "Alan", "Juan", "Joe", "Mason", "Lucas",
    # 91-100
    "Randy", "Willie", "Wayne", "Vincent", "Caleb", "Albert", "Luke", "Isaac", "Bradley", "Cameron",
)  # fmt: skip


def available_names(used_names: Iterable[str]) -> tuple[str, ...]:
    """Pula pomniejszona o imiona żywych postaci gracza (kolejność rankingu)."""
    used = set(used_names)
    return tuple(name for name in NAMES if name not in used)
