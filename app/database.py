from sqlalchemy import URL, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

SQLALCHEMY_DATABASE_URL = URL.create(
    "postgresql",
    username=settings.database_username,
    password=settings.database_password,
    host=settings.database_hostname,
    port=int(settings.database_port),
    database=settings.database_name,
)

# Each of the four workers also holds a dedicated LISTEN connection.
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, pool_size=5, max_overflow=5, pool_timeout=10,
    pool_pre_ping=True, hide_parameters=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
