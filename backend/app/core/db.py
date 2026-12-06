from sqlmodel import Session, SQLModel, create_engine, select

from app import crud
from app.core.config import settings
from app.models import User, UserCreate
from app.sqlmodule.queries import seed_static_data

engine = create_engine(str(settings.DATABASE_URL), pool_pre_ping=True)


# make sure all SQLModel models are imported (app.models) before initializing DB
# otherwise, SQLModel might fail to initialize relationships properly
# for more details: https://github.com/fastapi/full-stack-fastapi-template/issues/28


def init_db(session: Session) -> None:
    # Tabele szablonu (user, item) tworzy Alembic w prestart.sh. Tabele gry
    # (sqlmodule, zarejestrowane przez import w app.models) tworzy create_all,
    # bez migracji (2.19 pkt 5). create_all tworzy tylko brakujące tabele i nie
    # zmienia istniejących: po zmianie schematu skasuj bazę
    # (docker compose down -v) i utwórz ją od nowa.
    SQLModel.metadata.create_all(engine)

    user = session.exec(
        select(User).where(User.email == settings.FIRST_SUPERUSER)
    ).first()
    if not user:
        user_in = UserCreate(
            email=settings.FIRST_SUPERUSER,
            password=settings.FIRST_SUPERUSER_PASSWORD,
            is_superuser=True,
        )
        user = crud.create_user(session=session, user_create=user_in)

    # Dane stałe z pliku sqlmodule/seed_data.py: klasy, umiejętności, artefakty,
    # przedmioty (3.15). Idempotentne, więc można wywoływać przy każdym starcie.
    seed_static_data(session)
