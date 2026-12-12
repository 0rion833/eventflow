"""user location for recommendations

Revision ID: b2e4f6a8c0d1
Revises: a9c1e2f3b4d5
Create Date: 2026-12-11
"""

from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "b2e4f6a8c0d1"
down_revision: Union[str, None] = "a9c1e2f3b4d5"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    op.create_table(
        "user_locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", name="uq_user_locations_user"),
    )
    op.create_index("ix_user_locations_user_id", "user_locations", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_user_locations_user_id", table_name="user_locations")
    op.drop_table("user_locations")
