"""audit table permissions

The DDL in packages/schema/ddl.sql revokes UPDATE and DELETE on audit_event
from PUBLIC, so that an append-only log is append-only at the database and not
only by convention in the query code. The migration chain did not reproduce it,
so a database built by `alembic upgrade head` — which is how a deployment is
built — had a mutable audit log while the DDL and the tests said otherwise.

Revision ID: 7a1c3e9d5b22
Revises: 4c717459f9fd
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = '7a1c3e9d5b22'
down_revision: Union[str, None] = '4c717459f9fd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLite has no role system; the statement is PostgreSQL-only by design.
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("REVOKE UPDATE, DELETE ON audit_event FROM PUBLIC")


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # Restoring the grant is what a downgrade means here, even though a mutable
    # audit log is not a state anyone should want to be in.
    op.execute("GRANT UPDATE, DELETE ON audit_event TO PUBLIC")
