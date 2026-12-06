from datetime import datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from backend.models.ordem import now_utc


class MovimentacaoEstoque(SQLModel, table=True):
    __tablename__ = "movimentacoes_estoque"
    __table_args__ = (
        UniqueConstraint("request_id", name="uq_movimentacoes_estoque_request_id"),
        UniqueConstraint("corrige_movimentacao_id", name="uq_movimentacoes_estoque_correcao"),
    )

    id: int | None = Field(default=None, primary_key=True)
    ordem_id: int | None = Field(default=None, foreign_key="ordem.id", index=True)
    destino: str | None = Field(default=None, max_length=120)
    referencia_pedido: str | None = Field(default=None, max_length=120)
    produto_id: int = Field(foreign_key="produtos.id", index=True)
    usuario_id: int = Field(foreign_key="usuario.id")
    usuario_nome: str = Field(max_length=64)
    request_id: str = Field(max_length=36)
    tipo: str = Field(max_length=13)
    quantidade: int
    variacao: int
    saldo_resultante: int
    motivo: str = Field(max_length=500)
    criado_em: datetime = Field(default_factory=now_utc)
    corrige_movimentacao_id: int | None = Field(
        default=None, foreign_key="movimentacoes_estoque.id"
    )
