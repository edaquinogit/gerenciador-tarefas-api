from datetime import datetime

from sqlmodel import Field, SQLModel

from backend.models.ordem import now_utc


class SolicitacaoMaterial(SQLModel, table=True):
    __tablename__ = "solicitacoes_material"

    id: int | None = Field(default=None, primary_key=True)
    ordem_id: int = Field(foreign_key="ordem.id", index=True)
    material_id: int = Field(foreign_key="materiais.id")
    usuario_id: int = Field(foreign_key="usuario.id")
    usuario_nome: str = Field(max_length=64)
    request_id: str = Field(max_length=36, sa_column_kwargs={"unique": True})
    quantidade: int
    motivo: str = Field(max_length=500)
    criado_em: datetime = Field(default_factory=now_utc)
