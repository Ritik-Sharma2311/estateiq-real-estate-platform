"""sales assistant: calls and knowledge gaps

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """CREATE TABLE agent_calls (
            id uuid PRIMARY KEY,
            channel varchar(10) NOT NULL DEFAULT 'CHAT',
            status varchar(10) NOT NULL DEFAULT 'ACTIVE',
            state jsonb NOT NULL DEFAULT '{}'::jsonb,
            transcript jsonb NOT NULL DEFAULT '[]'::jsonb,
            handoff boolean NOT NULL DEFAULT false,
            handoff_reason varchar(200),
            handoff_resolved boolean NOT NULL DEFAULT false,
            caller_name varchar(120),
            caller_phone varchar(20),
            lead_enquiry_id uuid,
            turns integer NOT NULL DEFAULT 0,
            started_at timestamptz NOT NULL DEFAULT now(),
            ended_at timestamptz
        )"""
    )
    op.execute("CREATE INDEX idx_agent_calls_started ON agent_calls (started_at DESC)")
    op.execute("CREATE INDEX idx_agent_calls_queue ON agent_calls (started_at DESC) WHERE handoff AND NOT handoff_resolved")
    op.execute(
        """CREATE TABLE knowledge_gaps (
            id uuid PRIMARY KEY,
            call_id uuid REFERENCES agent_calls(id) ON DELETE SET NULL,
            question varchar(500) NOT NULL,
            reason varchar(30) NOT NULL,
            resolved boolean NOT NULL DEFAULT false,
            created_at timestamptz NOT NULL DEFAULT now()
        )"""
    )
    op.execute("CREATE INDEX idx_knowledge_gaps_open ON knowledge_gaps (created_at DESC) WHERE NOT resolved")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS knowledge_gaps")
    op.execute("DROP TABLE IF EXISTS agent_calls")
