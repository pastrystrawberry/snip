"""Construct the PostgreSQL engine and per-request SQLAlchemy sessions."""

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv
import os

load_dotenv()

DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "snip_db")
)

engine = create_engine(
    DATABASE_URL,
    echo=True,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)

Base = declarative_base()

def get_db():
    """Yield one SQLAlchemy session per request and always close its connection.

    Routes explicitly commit or roll back their mutations; the dependency only
    owns session lifetime, so a failed handler cannot leave a session checked
    out of the pool.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()