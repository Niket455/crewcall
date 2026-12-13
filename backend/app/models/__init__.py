"""All ORM models. Import every model module here so Alembic autogenerate sees its tables."""

from app.db import Base

__all__ = ["Base"]
