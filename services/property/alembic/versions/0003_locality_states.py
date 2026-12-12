"""give localities their real state, so a search for "Delhi" or "Haryana" can match the right set

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

STATES = {
    "Delhi": ["dwarka", "rohini", "janakpuri", "vasant-kunj"],
    "Haryana": ["gurugram", "faridabad"],
    "Uttar Pradesh": ["noida", "greater-noida", "indirapuram"],
}


def upgrade() -> None:
    for state, slugs in STATES.items():
        listed = ", ".join(f"'{s}'" for s in slugs)
        op.execute(f"UPDATE localities SET state = '{state}' WHERE slug IN ({listed}) AND state = 'India'")


def downgrade() -> None:
    op.execute("UPDATE localities SET state = 'India' WHERE state IN ('Delhi', 'Haryana', 'Uttar Pradesh')")
