from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from backend.api.materiais import permitir_materiais
from backend.core.security import get_current_user
from backend.database.connection import get_session
from backend.models import Material, Usuario
from backend.schemas.estoque_ordem import (
    AcabadoMovimentoRead,
    AcabadoOrdemCreate,
    AcabadoResumo,
    MaterialResumo,
    MovimentarMaterialOrdem,
    MovimentoMaterialOrdemRead,
    SolicitarMaterial,
)
from backend.schemas.material import MaterialRead, MovimentoRead
from backend.services import estoque_ordem, ordens

router = APIRouter(prefix="/ordens", tags=["Estoque por ordem"])


@router.get("/{ordem_id}/materiais/catalogo", response_model=list[MaterialRead])
def catalogo(
    ordem_id: int,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    ordens.permitir(usuario, "PRODUCAO")
    ordens.buscar(session, ordem_id, usuario)
    return session.exec(select(Material).order_by(Material.codigo)).all()


@router.get("/{ordem_id}/materiais", response_model=list[MaterialResumo])
def listar(
    ordem_id: int,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    ordens.buscar(session, ordem_id, usuario)
    return estoque_ordem.listar_materiais(session, ordem_id)


@router.post("/{ordem_id}/materiais", response_model=MaterialResumo, status_code=201)
def solicitar(
    ordem_id: int,
    dados: SolicitarMaterial,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    return estoque_ordem.solicitar(session, ordem_id, dados, usuario)


@router.get("/{ordem_id}/materiais/movimentacoes", response_model=list[MovimentoMaterialOrdemRead])
def extrato(
    ordem_id: int,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    ordens.buscar(session, ordem_id, usuario)
    return estoque_ordem.extrato_materiais(session, ordem_id)


@router.post(
    "/{ordem_id}/materiais/{solicitacao_id}/movimentacoes",
    response_model=MovimentoRead,
    status_code=201,
)
def movimentar(
    ordem_id: int,
    solicitacao_id: int,
    dados: MovimentarMaterialOrdem,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(permitir_materiais),
):
    return estoque_ordem.movimentar_material(session, ordem_id, solicitacao_id, dados, usuario)


@router.get("/{ordem_id}/acabados", response_model=AcabadoResumo)
def consultar_acabados(
    ordem_id: int,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    ordens.buscar(session, ordem_id, usuario)
    return estoque_ordem.resumo_acabados(session, ordem_id)


@router.post("/{ordem_id}/acabados", response_model=AcabadoMovimentoRead, status_code=201)
def movimentar_acabado(
    ordem_id: int,
    dados: AcabadoOrdemCreate,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    return estoque_ordem.movimentar_acabado(session, ordem_id, dados, usuario)
