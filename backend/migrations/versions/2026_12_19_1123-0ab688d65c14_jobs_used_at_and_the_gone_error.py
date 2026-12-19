"""jobs: used_at (a result is used once) and the "gone" error code

Revision ID: 0ab688d65c14
Revises: 7e9d11c2bfb1
Create Date: 2026-12-19 11:23:02.281284

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0ab688d65c14"
down_revision: str | Sequence[str] | None = "7e9d11c2bfb1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


OLD_CODES = ["limit_reached", "busy", "unavailable", "refused", "invalid_output", "internal"]
NEW_CODES = [*OLD_CODES[:-1], "gone", "internal"]


def _codes_check(codes: list[str]) -> str:
    return "error_code IN (" + ", ".join(f"'{code}'" for code in codes) + ")"


def upgrade() -> None:
    op.add_column("jobs", sa.Column("used_at", sa.DateTime(timezone=True), nullable=True))
    # Alembic doesn't notice a changed CHECK, so the enum's new value is added by hand.
    op.drop_constraint(op.f("ck_jobs_error_code"), "jobs", type_="check")
    op.create_check_constraint(op.f("ck_jobs_error_code"), "jobs", _codes_check(NEW_CODES))


def downgrade() -> None:
    op.execute("UPDATE jobs SET error_code = 'internal' WHERE error_code = 'gone'")
    op.drop_constraint(op.f("ck_jobs_error_code"), "jobs", type_="check")
    op.create_check_constraint(op.f("ck_jobs_error_code"), "jobs", _codes_check(OLD_CODES))
    op.drop_column("jobs", "used_at")
