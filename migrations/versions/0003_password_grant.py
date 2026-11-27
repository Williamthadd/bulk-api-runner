"""auth profiles: username and password for the OAuth2 password grant

Revision ID: 0003_password_grant
Revises: 0002_auth_profiles
Create Date: 2026-11-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_password_grant"
down_revision = "0002_auth_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auth_profiles", sa.Column("username", sa.String(500), nullable=False, server_default=""))
    op.add_column("auth_profiles", sa.Column("password", sa.Text, nullable=True))   # Fernet-encrypted


def downgrade() -> None:
    op.drop_column("auth_profiles", "password")
    op.drop_column("auth_profiles", "username")
