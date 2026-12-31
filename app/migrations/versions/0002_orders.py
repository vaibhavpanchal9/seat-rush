"""Step 2: orders. One order is several seats of one evening, held together and paid once.

No row that exists is changed: an old hold has no order. A version without this step can go on
working with these tables while it runs, but it cannot start with them, because it does not know the
step. So this step has a commit of its own that works like version 1.1, and a rollback goes back to
that one (entry 82 of docs/decisions.md, and docs/runbook.md).
"""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE orders (
            id         uuid PRIMARY KEY,  -- the page makes it: the same request twice is one order
            buyer_id   bigint NOT NULL REFERENCES buyers,
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("ALTER TABLE holds ADD COLUMN order_id uuid REFERENCES orders")
    op.execute("CREATE INDEX holds_order_id ON holds (order_id) WHERE order_id IS NOT NULL")
    op.execute("""
        ALTER TABLE idempotency_keys
            ALTER COLUMN hold_id DROP NOT NULL,
            ADD COLUMN order_id uuid REFERENCES orders,
            ADD CHECK ((hold_id IS NULL) <> (order_id IS NULL))
    """)
