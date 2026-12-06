"""Saldo transacional e extrato de estoque."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("produtos") as batch:
        batch.add_column(sa.Column("saldo", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(
            sa.Column("estoque_iniciado", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.create_check_constraint("ck_produtos_saldo_nao_negativo", "saldo >= 0")
    op.create_table(
        "movimentacoes_estoque",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("produto_id", sa.Integer(), sa.ForeignKey("produtos.id"), nullable=False),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("usuario_nome", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("tipo", sa.String(13), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.Column("variacao", sa.Integer(), nullable=False),
        sa.Column("saldo_resultante", sa.Integer(), nullable=False),
        sa.Column("motivo", sa.String(500), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.Column(
            "corrige_movimentacao_id", sa.Integer(), sa.ForeignKey("movimentacoes_estoque.id")
        ),
        sa.UniqueConstraint("request_id", name="uq_movimentacoes_estoque_request_id"),
        sa.UniqueConstraint("corrige_movimentacao_id", name="uq_movimentacoes_estoque_correcao"),
    )
    op.create_index("ix_movimentacoes_estoque_produto_id", "movimentacoes_estoque", ["produto_id"])


def downgrade():
    raise RuntimeError("A reversão apagaria o histórico de estoque. Restaure um backup.")
