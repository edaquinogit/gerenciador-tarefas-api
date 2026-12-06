"""Cadastro de produtos acabados."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "produtos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codigo", sa.String(64), nullable=False),
        sa.Column("descricao", sa.String(150), nullable=False),
        sa.Column("categoria", sa.String(80), nullable=False),
        sa.Column("unidade", sa.String(5), nullable=False),
        sa.Column("tamanho", sa.String(50), nullable=False),
        sa.Column("cor", sa.String(50), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("codigo", name="uq_produtos_codigo"),
    )


def downgrade():
    op.drop_table("produtos")
