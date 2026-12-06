from datetime import date, datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from backend.models.ordem import now_utc


class Apontamento(SQLModel, table=True):
    __tablename__ = "apontamentos_producao"
    __table_args__ = (UniqueConstraint("usuario_id", "request_id", name="uq_apontamento_envio"),)

    id: int | None = Field(default=None, primary_key=True)
    usuario_id: int = Field(foreign_key="usuario.id")
    usuario_nome: str
    setor: str
    dia: date = Field(index=True)
    produto: str
    quantidade: int
    unidade: str
    request_id: str
    criado_em: datetime = Field(default_factory=now_utc)
