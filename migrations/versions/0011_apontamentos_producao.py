"""Registros individuais de produção."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "apontamentos_producao",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("usuario_nome", sa.String(), nullable=False),
        sa.Column("setor", sa.String(), nullable=False),
        sa.Column("dia", sa.Date(), nullable=False),
        sa.Column("produto", sa.String(), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.Column("unidade", sa.String(), nullable=False),
        sa.Column("request_id", sa.String(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("usuario_id", "request_id", name="uq_apontamento_envio"),
    )
    op.create_index("ix_apontamentos_producao_dia", "apontamentos_producao", ["dia"])


def downgrade():
    raise RuntimeError("A reversão apagaria os registros de produção. Restaure um backup.")
