"""Columns shared by most tables."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Enum, func, text
from sqlalchemy.orm import Mapped, mapped_column


def text_enum(enum: type[StrEnum], name: str) -> Enum:
    """A Python enum stored as VARCHAR + CHECK (values in lowercase), not a native Postgres ENUM.

    Adding or removing a value later is an ordinary constraint change in a migration, not an
    ALTER TYPE headache. `name` becomes the CHECK constraint's name: ck_<table>_<name>.
    """
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda e: [m.value for m in e],
    )


class UUIDPrimaryKeyMixin:
    # default: SQLAlchemy generates the id in Python at flush, and code may also assign one up
    # front (e.g. linking the rows of an AI draft before saving). server_default: raw SQL inserts
    # (seeds, pg_cron jobs) get an id too.
    # uuid4 for now; UUIDv7 (time-ordered, kinder to indexes) once we're on Python 3.14 / PG 18.
    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


class TimestampMixin:
    # eager_defaults: fetch DB-generated values (updated_at after an UPDATE) via RETURNING in the
    # same statement. Otherwise the attribute is "expired", and reading it in async code raises
    # instead of silently reloading.
    __mapper_args__ = {"eager_defaults": True}

    # Set by Postgres (now() is UTC-aware timestamptz), so app-server clocks don't matter.
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
