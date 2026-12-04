"""место проведения активности свободным текстом

Revision ID: b7c2e4f6a8d1
Revises: a7d3f9c1b2e4
Create Date: 2026-11-06 18:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c2e4f6a8d1"
down_revision: Union[str, None] = "a7d3f9c1b2e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("activities", sa.Column("place", sa.String(length=120), nullable=True))

    # Старые залы становятся текстом места, привязка к залам больше не нужна.
    op.execute(
        """
        UPDATE activities
        SET place = (SELECT rooms.name FROM rooms WHERE rooms.id = activities.room_id)
        WHERE room_id IS NOT NULL
        """
    )
    op.execute("UPDATE activities SET room_id = NULL")

    # Запись больше не ограничивается местами активности: потолок — масштаб события.
    op.execute(
        """
        UPDATE activities
        SET capacity = COALESCE(
            (
                SELECT CASE events.scale
                    WHEN 'large' THEN 500
                    WHEN 'huge' THEN 10000
                    ELSE 120
                END
                FROM events
                WHERE events.id = activities.event_id
            ),
            120
        )
        """
    )


def downgrade() -> None:
    op.drop_column("activities", "place")
