"""Destinatário individual opcional nas ordens."""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    if not op.get_context().as_sql:
        esquema = sa.inspect(op.get_bind())
        if any(coluna["name"] == "destinatario_id" for coluna in esquema.get_columns("ordem")):
            # O pacote anterior de ordens individuais também usava o identificador 0012.
            if not esquema.has_table("materiais"):
                import_module("migrations.versions.0012_estoque_materiais").upgrade()
            return
    with op.batch_alter_table("ordem") as batch:
        batch.add_column(sa.Column("destinatario_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_ordem_destinatario", "usuario", ["destinatario_id"], ["id"])
        batch.create_index("ix_ordem_destinatario_id", ["destinatario_id"])


def downgrade():
    raise RuntimeError("A reversão tornaria ordens individuais visíveis. Restaure um backup.")
