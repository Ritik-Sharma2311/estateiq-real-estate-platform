"""guest enquiries: no account needed, with the channel they came from

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE enquiries ALTER COLUMN contact_email DROP NOT NULL")
    op.execute("ALTER TABLE enquiries ADD COLUMN source varchar(10) NOT NULL DEFAULT 'WEB'")
    op.execute("ALTER TABLE enquiries ADD CONSTRAINT ck_enquiries_source CHECK (source IN ('WEB','WHATSAPP','VOICE','CHAT'))")
    op.execute("ALTER TABLE enquiries ADD COLUMN budget varchar(60)")
    op.execute("ALTER TABLE enquiries DROP CONSTRAINT ck_property_enquiry_has_target")
    op.execute("ALTER TABLE enquiries ADD CONSTRAINT ck_property_enquiry_has_target CHECK (kind = 'GENERAL' OR property_id IS NOT NULL)")
    op.execute("CREATE INDEX idx_enquiries_phone ON enquiries (contact_phone) WHERE contact_phone IS NOT NULL")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_enquiries_phone")
    op.execute("ALTER TABLE enquiries DROP CONSTRAINT ck_property_enquiry_has_target")
    op.execute("DELETE FROM enquiries WHERE consumer_id IS NULL AND kind = 'PROPERTY'")
    op.execute("ALTER TABLE enquiries ADD CONSTRAINT ck_property_enquiry_has_target CHECK (kind = 'GENERAL' OR (property_id IS NOT NULL AND consumer_id IS NOT NULL))")
    op.execute("ALTER TABLE enquiries DROP COLUMN budget")
    op.execute("ALTER TABLE enquiries DROP CONSTRAINT ck_enquiries_source")
    op.execute("ALTER TABLE enquiries DROP COLUMN source")
    op.execute("UPDATE enquiries SET contact_email = 'unknown@invalid.local' WHERE contact_email IS NULL")
    op.execute("ALTER TABLE enquiries ALTER COLUMN contact_email SET NOT NULL")
