from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from backend.core.security import get_current_user
from backend.database.connection import get_session
from backend.models import Apontamento, EventoOrdem, Ordem, Usuario
from backend.services.visibilidade_ordens import ordens_visiveis

router = APIRouter(prefix="/produtividade", tags=["Produtividade"])
FUSO = ZoneInfo("America/Bahia")


class Registro(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    produto: Annotated[str, Field(min_length=1, max_length=150)]
    quantidade: Annotated[int, Field(strict=True, gt=0, le=1_000_000)]
    unidade: Literal["pecas", "kits"]
    request_id: UUID


def exigir_funcionario_producao(user: Usuario):
    if user.perfil != "FUNCIONARIO" or user.setor != "PRODUCAO":
        raise HTTPException(403, "A produtividade é restrita ao setor de Produção.")


@router.get("")
def listar(
    dia: date,
    session: Session = Depends(get_session),
    user: Usuario = Depends(get_current_user),
):
    query = select(Apontamento).where(Apontamento.dia == dia, Apontamento.setor == "PRODUCAO")
    if user.perfil != "ADMIN":
        exigir_funcionario_producao(user)
        query = query.where(Apontamento.usuario_id == user.id)
    return session.exec(query.order_by(Apontamento.id.desc())).all()


@router.post("", status_code=201)
def registrar(
    dados: Registro,
    session: Session = Depends(get_session),
    user: Usuario = Depends(get_current_user),
):
    exigir_funcionario_producao(user)

    valores = dados.model_dump(mode="json")
    usuario_id = user.id

    def buscar_reenvio():
        anterior = session.exec(
            select(Apontamento).where(
                Apontamento.usuario_id == usuario_id,
                Apontamento.request_id == valores["request_id"],
            )
        ).first()
        if anterior and any(getattr(anterior, campo) != valor for campo, valor in valores.items()):
            raise HTTPException(409, "Este envio já foi registrado com outros dados.")
        return anterior

    if anterior := buscar_reenvio():
        return anterior
    registro = Apontamento(
        **valores,
        usuario_id=usuario_id,
        usuario_nome=user.username,
        setor=user.setor,
        dia=datetime.now(FUSO).date(),
    )
    session.add(registro)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if anterior := buscar_reenvio():
            return anterior
        raise
    session.refresh(registro)
    return registro


@router.get("/sinais")
def sinais(
    session: Session = Depends(get_session),
    user: Usuario = Depends(get_current_user),
):
    eventos = apontamentos = 0
    consulta = (
        select(func.max(EventoOrdem.id))
        .join(Ordem, Ordem.id == EventoOrdem.ordem_id)
        .where(ordens_visiveis(user))
    )
    if user.perfil == "ADMIN" or user.setor == "PRODUCAO":
        eventos = session.exec(consulta).one() or 0
    elif user.setor in {"SOLICITACAO", "COLETA_EMBALAGEM"}:
        eventos = session.exec(consulta.where(Ordem.destinatario_id == user.id)).one() or 0
    if user.perfil == "ADMIN":
        apontamentos = (
            session.exec(
                select(func.max(Apontamento.id)).where(Apontamento.setor == "PRODUCAO")
            ).one()
            or 0
        )
    return {"ordens": eventos, "apontamentos": apontamentos}
