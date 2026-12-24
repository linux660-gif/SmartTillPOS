from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from .config import SERVICE_DIR, setting


def database_url() -> str:
    value = setting("SUPPLIERS_DATABASE_URL")
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError("Invalid SUPPLIERS_DATABASE_URL") from None
    if (
        url.get_backend_name() == "sqlite"
        and url.database
        and url.database != ":memory:"
        and not url.database.startswith("file:")
    ):
        return str(url.set(database=(SERVICE_DIR / url.database).as_posix()))
    return value


def make_engine(url: str) -> Engine:
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True)

    options = {"poolclass": StaticPool} if url in ("sqlite://", "sqlite:///:memory:") else {}
    engine = create_engine(url, connect_args={"check_same_thread": False}, **options)

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


@contextmanager
def write(db: Session):
    # A retry or event may have changed these rows during the upstream call.
    db.expunge_all()
    with db.begin():
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield
