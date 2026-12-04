"""organizer+, профиль, масштаб события, этаж зала, комментарии, аудит

Revision ID: c2f8a1d94b70
Revises: 155968b27a9c
Create Date: 2026-11-05 12:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2f8a1d94b70"
down_revision: Union[str, None] = "155968b27a9c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Профиль пользователя и статус «Организатор+» (выдаёт только локальная админка).
    op.add_column(
        "users",
        sa.Column("organizer_plus", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("users", sa.Column("avatar_url", sa.String(length=800), nullable=True))
    op.add_column("users", sa.Column("bio", sa.String(length=600), nullable=True))
    op.add_column("users", sa.Column("website", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("telegram", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("vk", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("github", sa.String(length=120), nullable=True))

    # Масштаб мероприятия: small / large / huge.
    op.add_column(
        "events",
        sa.Column("scale", sa.String(length=16), nullable=False, server_default="small"),
    )

    # Этаж/крыло аудитории вместо карты в каждом зале.
    op.add_column("rooms", sa.Column("floor", sa.String(length=60), nullable=True))

    op.create_table(
        "comments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(text) > 0", name="ck_comments_text"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_comments_event_id"), "comments", ["event_id"], unique=False)
    op.create_index(op.f("ix_comments_user_id"), "comments", ["user_id"], unique=False)
    op.create_index("ix_comments_event_created", "comments", ["event_id", "created_at"], unique=False)

    op.create_table(
        "admin_audit_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=120), nullable=False),
        sa.Column("target_user_id", sa.Integer(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("ip", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_admin_audit_log_target_user_id"), "admin_audit_log", ["target_user_id"], unique=False)
    op.create_index("ix_admin_audit_created", "admin_audit_log", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_admin_audit_created", table_name="admin_audit_log")
    op.drop_index(op.f("ix_admin_audit_log_target_user_id"), table_name="admin_audit_log")
    op.drop_table("admin_audit_log")

    op.drop_index("ix_comments_event_created", table_name="comments")
    op.drop_index(op.f("ix_comments_user_id"), table_name="comments")
    op.drop_index(op.f("ix_comments_event_id"), table_name="comments")
    op.drop_table("comments")

    op.drop_column("rooms", "floor")
    op.drop_column("events", "scale")

    op.drop_column("users", "github")
    op.drop_column("users", "vk")
    op.drop_column("users", "telegram")
    op.drop_column("users", "website")
    op.drop_column("users", "bio")
    op.drop_column("users", "avatar_url")
    op.drop_column("users", "organizer_plus")
