"""Estoque de tecidos e insumos por posição, com histórico de movimentações."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "materiais",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codigo", sa.String(64), unique=True, nullable=False),
        sa.Column("descricao", sa.String(150), nullable=False),
        sa.Column("categoria", sa.String(16), nullable=False),
        sa.Column("unidade", sa.String(4), nullable=False),
        sa.Column("tipo_tecido", sa.String(80), nullable=False),
        sa.Column("cor", sa.String(80), nullable=False),
        sa.Column("largura_mm", sa.Integer()),
    )
    op.create_table(
        "posicoes_material",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("material_id", sa.Integer(), sa.ForeignKey("materiais.id"), nullable=False),
        sa.Column("codigo", sa.String(64), nullable=False),
        sa.Column("localizacao", sa.String(120), nullable=False),
        sa.Column("lote", sa.String(80), nullable=False),
        sa.Column("tipo", sa.String(8), nullable=False),
        sa.Column("saldo", sa.Integer(), nullable=False),
        sa.Column("iniciado", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("material_id", "codigo", name="uq_posicao_material_codigo"),
        sa.CheckConstraint("saldo >= 0", name="ck_posicao_material_saldo"),
    )
    op.create_table(
        "movimentos_material",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "posicao_id", sa.Integer(), sa.ForeignKey("posicoes_material.id"), nullable=False
        ),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("usuario_nome", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(36), unique=True, nullable=False),
        sa.Column("assinatura", sa.String(64), nullable=False),
        sa.Column("tipo", sa.String(16), nullable=False),
        sa.Column("variacao", sa.Integer(), nullable=False),
        sa.Column("saldo_resultante", sa.Integer(), nullable=False),
        sa.Column("motivo", sa.String(500), nullable=False),
        sa.Column("fornecedor", sa.String(150), nullable=False),
        sa.Column("nota_fiscal", sa.String(80), nullable=False),
        sa.Column("destino", sa.String(120), nullable=False),
        sa.Column("origem_id", sa.Integer(), sa.ForeignKey("movimentos_material.id")),
        sa.Column("estorno_de", sa.Integer(), sa.ForeignKey("movimentos_material.id"), unique=True),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_movimentos_material_posicao_id", "movimentos_material", ["posicao_id"])
    op.create_index("ix_movimentos_material_origem_id", "movimentos_material", ["origem_id"])
    op.create_table(
        "anexos_material",
        sa.Column(
            "movimento_id", sa.Integer(), sa.ForeignKey("movimentos_material.id"), primary_key=True
        ),
        sa.Column("pdf", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    raise RuntimeError("A reversão apagaria os registros de materiais. Restaure um backup.")
