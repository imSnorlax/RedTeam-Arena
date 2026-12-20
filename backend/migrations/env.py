from alembic import context
from sqlalchemy import create_engine, inspect, pool, text

from app import models  # register all ORM tables
from app.core.config import database_url
from app.database.base import Base

if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.begin() as connection:
        # This repository uses revision identifiers longer than Alembic's
        # historical VARCHAR(32) default (0008 is 47 chars). PostgreSQL enforces
        # that length when Alembic records a revision, so widen/create its own
        # metadata table before any migration tries to advance it.
        if connection.dialect.name == "postgresql":
            if inspect(connection).has_table("alembic_version"):
                connection.execute(text(
                    "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)"
                ))
            else:
                connection.execute(text(
                    "CREATE TABLE alembic_version (version_num VARCHAR(128) NOT NULL PRIMARY KEY)"
                ))
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        context.run_migrations()
