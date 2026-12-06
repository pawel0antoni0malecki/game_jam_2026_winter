"""Wspólne narzędzia testów API gry.

Fixtures session i api są w conftest.py tego katalogu.
"""

import uuid
from datetime import timedelta

from sqlmodel import Session

from app.core.security import create_access_token
from app.models import User
from tests.utils.utils import random_email


def login(
    session: Session, superuser: bool = False
) -> tuple[dict[str, str], uuid.UUID]:
    """Nowy użytkownik i nagłówek z jego tokenem JWT."""
    user = User(
        email=random_email(), hashed_password="nie-hasło", is_superuser=superuser
    )
    session.add(user)
    session.commit()
    token = create_access_token(user.id, timedelta(minutes=10))
    return {"Authorization": f"Bearer {token}"}, user.id
