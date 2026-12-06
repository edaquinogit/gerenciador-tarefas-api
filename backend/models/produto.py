from sqlalchemy import CheckConstraint, UniqueConstraint, false
from sqlmodel import Field, SQLModel


class Produto(SQLModel, table=True):
    __tablename__ = "produtos"
    __table_args__ = (
        UniqueConstraint("codigo", name="uq_produtos_codigo"),
        CheckConstraint("saldo >= 0", name="ck_produtos_saldo_nao_negativo"),
    )

    id: int | None = Field(default=None, primary_key=True)
    codigo: str = Field(max_length=64)
    descricao: str = Field(max_length=150)
    categoria: str = Field(max_length=80)
    unidade: str = Field(max_length=5)
    tamanho: str = Field(default="", max_length=50)
    cor: str = Field(default="", max_length=50)
    ativo: bool = True
    saldo: int = Field(default=0, sa_column_kwargs={"server_default": "0"})
    estoque_iniciado: bool = Field(default=False, sa_column_kwargs={"server_default": false()})
