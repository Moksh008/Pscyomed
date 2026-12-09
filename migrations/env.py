"""Alembic environment: uses INDOPSYCHE_DATABASE_URL and the application's ORM metadata."""
from alembic import context

from apps.api import models  # noqa: F401  (registers tables on Base.metadata)
from apps.api.config import get_settings
from apps.api.database import Base, make_engine

target_metadata = Base.metadata


def render_item(type_, obj, autogen_context):
    """Render the app's UTCDateTime decorator as a plain timezone-aware DateTime in migration scripts."""
    if type_ == "type" and type(obj).__name__ == "UTCDateTime":
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations_offline() -> None:
    context.configure(url=get_settings().database_url, target_metadata=target_metadata, literal_binds=True,
                      render_as_batch=True, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine(get_settings().database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True,
                          render_item=render_item)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
