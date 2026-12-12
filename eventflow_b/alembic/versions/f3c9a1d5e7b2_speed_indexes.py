"""speed indexes for event lists

Revision ID: f3c9a1d5e7b2
Revises: d4a1c7e93f20
Create Date: 2026-12-10
"""

from typing import Union

from alembic import op

revision: str = "f3c9a1d5e7b2"
down_revision: Union[str, None] = "d4a1c7e93f20"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # Публичная программа: фильтр по is_published + сортировка по starts_at.
    op.create_index("ix_events_published_start", "events", ["is_published", "starts_at"])
    # Панель организатора: его мероприятия по датам.
    op.create_index("ix_events_organizer_start", "events", ["organizer_id", "starts_at"])


def downgrade() -> None:
    op.drop_index("ix_events_published_start", table_name="events")
    op.drop_index("ix_events_organizer_start", table_name="events")
