"""Solicitações de materiais e estoque rastreado por ordem."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "solicitacoes_material",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ordem_id", sa.Integer(), sa.ForeignKey("ordem.id"), nullable=False),
        sa.Column("material_id", sa.Integer(), sa.ForeignKey("materiais.id"), nullable=False),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("usuario_nome", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False, unique=True),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.Column("motivo", sa.String(500), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_solicitacoes_material_ordem_id", "solicitacoes_material", ["ordem_id"])
    with op.batch_alter_table("movimentos_material") as batch:
        batch.add_column(sa.Column("solicitacao_id", sa.Integer()))
        batch.create_foreign_key(
            "fk_movimento_material_solicitacao", "solicitacoes_material", ["solicitacao_id"], ["id"]
        )
        batch.create_index("ix_movimentos_material_solicitacao_id", ["solicitacao_id"])
    with op.batch_alter_table("movimentacoes_estoque") as batch:
        batch.add_column(sa.Column("ordem_id", sa.Integer()))
        batch.add_column(sa.Column("destino", sa.String(120)))
        batch.add_column(sa.Column("referencia_pedido", sa.String(120)))
        batch.create_foreign_key("fk_movimentacao_estoque_ordem", "ordem", ["ordem_id"], ["id"])
        batch.create_index("ix_movimentacoes_estoque_ordem_id", ["ordem_id"])


def downgrade():
    raise RuntimeError("A reversão apagaria os vínculos de estoque. Restaure um backup.")
