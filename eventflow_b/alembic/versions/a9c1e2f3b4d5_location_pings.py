"""location pings for registered participants

Revision ID: a9c1e2f3b4d5
Revises: f3c9a1d5e7b2
Create Date: 2026-12-11
"""

from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "a9c1e2f3b4d5"
down_revision: Union[str, None] = "f3c9a1d5e7b2"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # Координаты площадки: без них нельзя показать карту и посчитать расстояние.
    op.add_column("events", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("events", sa.Column("longitude", sa.Float(), nullable=True))

    op.create_table(
        "location_pings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "event_id",
            sa.Integer(),
            sa.ForeignKey("events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_location_pings_user_id", "location_pings", ["user_id"])
    op.create_index("ix_location_pings_event_id", "location_pings", ["event_id"])
    op.create_index(
        "ix_location_pings_event_created", "location_pings", ["event_id", "created_at"]
    )
    op.create_index(
        "ix_location_pings_user_event", "location_pings", ["user_id", "event_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_location_pings_user_event", table_name="location_pings")
    op.drop_index("ix_location_pings_event_created", table_name="location_pings")
    op.drop_index("ix_location_pings_event_id", table_name="location_pings")
    op.drop_index("ix_location_pings_user_id", table_name="location_pings")
    op.drop_table("location_pings")
    op.drop_column("events", "longitude")
    op.drop_column("events", "latitude")
