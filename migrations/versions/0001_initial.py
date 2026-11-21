"""Initial schema: person, area, record, record_person, record_issue, jira_snapshot.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the six MVP tables."""
    op.create_table(
        "person",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("email", sa.String(254)),
        sa.Column("jira_account_id", sa.String(100)),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("name", name="uq_person_name"),
        sa.UniqueConstraint("jira_account_id", name="uq_person_jira_account_id"),
    )
    op.create_table(
        "area",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("name", name="uq_area_name"),
    )
    op.create_table(
        "record",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=False),
        sa.Column("requester", sa.String(200)),
        sa.Column("area_id", sa.Integer(), sa.ForeignKey("area.id")),
        sa.Column("impact", sa.Text()),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime()),
        sa.CheckConstraint("kind IN ('meeting', 'emergency', 'unofficial')", name="ck_record_kind"),
        sa.CheckConstraint("duration_min BETWEEN 1 AND 1440", name="ck_record_duration_min"),
    )
    op.create_table(
        "record_person",
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("record.id"), primary_key=True),
        sa.Column("person_id", sa.Integer(), sa.ForeignKey("person.id"), primary_key=True),
    )
    op.create_table(
        "record_issue",
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("record.id"), primary_key=True),
        sa.Column("issue_key", sa.String(50), primary_key=True),
        sa.Column("relation", sa.String(20), nullable=False),
        sa.CheckConstraint("relation IN ('related', 'blocked')", name="ck_record_issue_relation"),
    )
    op.create_table(
        "jira_snapshot",
        sa.Column("cache_key", sa.String(64), primary_key=True),
        sa.Column("filter_label", sa.String(200), nullable=False),
        sa.Column("final_jql", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("issues_json", sa.Text()),
    )


def downgrade() -> None:
    """Drop the six MVP tables."""
    op.drop_table("jira_snapshot")
    op.drop_table("record_issue")
    op.drop_table("record_person")
    op.drop_table("record")
    op.drop_table("area")
    op.drop_table("person")
