from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select

from backend.core.security import get_current_user
from backend.database.connection import get_session
from backend.models import MovimentacaoEstoque, Ordem, Produto, Usuario
from backend.schemas.estoque import MovimentacaoCreate, MovimentacaoRead, SaldoRead
from backend.services import estoque
from backend.services.visibilidade_ordens import ordens_visiveis

router = APIRouter(prefix="/estoque/produtos", tags=["Estoque"])


@router.get("", response_model=list[SaldoRead])
def listar_saldos(
    depois_de: int = Query(0, ge=0),
    limite: int = Query(50, ge=1, le=100),
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    estoque.permitir(usuario)
    consulta = select(Produto).where(Produto.id > depois_de).order_by(Produto.id).limit(limite)
    return session.exec(consulta).all()


@router.get("/{produto_id}/saldo", response_model=SaldoRead)
def consultar_saldo(
    produto_id: int,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    estoque.permitir(usuario)
    return estoque.buscar_produto(session, produto_id)


@router.get("/{produto_id}/movimentacoes", response_model=list[MovimentacaoRead])
def extrato(
    produto_id: int,
    antes_de: int | None = Query(None, gt=0),
    limite: int = Query(50, ge=1, le=100),
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    estoque.permitir(usuario)
    estoque.buscar_produto(session, produto_id)
    consulta = select(MovimentacaoEstoque).where(MovimentacaoEstoque.produto_id == produto_id)
    if usuario.perfil != "ADMIN":
        visiveis = select(Ordem.id).where(ordens_visiveis(usuario))
        consulta = consulta.where(
            MovimentacaoEstoque.ordem_id.is_(None) | MovimentacaoEstoque.ordem_id.in_(visiveis)
        )
    if antes_de is not None:
        consulta = consulta.where(MovimentacaoEstoque.id < antes_de)
    return session.exec(consulta.order_by(MovimentacaoEstoque.id.desc()).limit(limite)).all()


@router.post("/{produto_id}/movimentacoes", response_model=MovimentacaoRead, status_code=201)
def registrar(
    produto_id: int,
    dados: MovimentacaoCreate,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(get_current_user),
):
    return estoque.movimentar(session, produto_id, dados, usuario)
