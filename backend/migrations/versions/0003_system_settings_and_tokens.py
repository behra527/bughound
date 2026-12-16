"""Add system_settings table and github_token to tickets."""

from alembic import op
import sqlalchemy as sa

revision = "0003_settings_and_tokens"
down_revision = "0002_admin_repo_assignment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=100), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("tickets", sa.Column("github_token", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "github_token")
    op.drop_table("system_settings")
