from datetime import datetime

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import Field, SQLModel

from backend.models.ordem import now_utc


class Material(SQLModel, table=True):
    __tablename__ = "materiais"

    id: int | None = Field(default=None, primary_key=True)
    codigo: str = Field(max_length=64, sa_column_kwargs={"unique": True})
    descricao: str = Field(max_length=150)
    categoria: str = Field(max_length=16)
    unidade: str = Field(max_length=4)
    tipo_tecido: str = Field(default="", max_length=80)
    cor: str = Field(default="", max_length=80)
    largura_mm: int | None = None


class PosicaoMaterial(SQLModel, table=True):
    __tablename__ = "posicoes_material"
    __table_args__ = (
        UniqueConstraint("material_id", "codigo", name="uq_posicao_material_codigo"),
        CheckConstraint("saldo >= 0", name="ck_posicao_material_saldo"),
    )

    id: int | None = Field(default=None, primary_key=True)
    material_id: int = Field(foreign_key="materiais.id")
    codigo: str = Field(max_length=64)
    localizacao: str = Field(max_length=120)
    lote: str = Field(default="", max_length=80)
    tipo: str = Field(max_length=8)
    saldo: int = 0
    iniciado: bool = False


class MovimentoMaterial(SQLModel, table=True):
    __tablename__ = "movimentos_material"

    id: int | None = Field(default=None, primary_key=True)
    solicitacao_id: int | None = Field(
        default=None, foreign_key="solicitacoes_material.id", index=True
    )
    posicao_id: int = Field(foreign_key="posicoes_material.id", index=True)
    usuario_id: int = Field(foreign_key="usuario.id")
    usuario_nome: str = Field(max_length=64)
    request_id: str = Field(max_length=36, sa_column_kwargs={"unique": True})
    assinatura: str = Field(max_length=64)
    tipo: str = Field(max_length=16)
    variacao: int
    saldo_resultante: int
    motivo: str = Field(max_length=500)
    fornecedor: str = Field(default="", max_length=150)
    nota_fiscal: str = Field(default="", max_length=80)
    destino: str = Field(default="", max_length=120)
    origem_id: int | None = Field(default=None, foreign_key="movimentos_material.id", index=True)
    estorno_de: int | None = Field(
        default=None, foreign_key="movimentos_material.id", sa_column_kwargs={"unique": True}
    )
    criado_em: datetime = Field(default_factory=now_utc)


class NotaMaterial(SQLModel, table=True):
    __tablename__ = "anexos_material"

    movimento_id: int = Field(primary_key=True, foreign_key="movimentos_material.id")
    pdf: bytes
