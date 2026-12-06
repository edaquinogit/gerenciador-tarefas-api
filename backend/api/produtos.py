from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, update

from backend.core.security import require_admin
from backend.database.connection import get_session
from backend.models.movimentacao_estoque import MovimentacaoEstoque
from backend.models.produto import Produto
from backend.schemas.produto import ProdutoCreate, ProdutoRead, ProdutoUpdate

router = APIRouter(
    prefix="/admin/produtos",
    tags=["Produtos"],
    dependencies=[Depends(require_admin)],
)


def salvar(session: Session, produto: Produto) -> Produto:
    codigo = produto.codigo
    produto_id = produto.id
    session.add(produto)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        ident = session.exec(select(Produto.id).where(Produto.codigo == codigo)).first()
        if ident is not None and ident != produto_id:
            raise HTTPException(409, "Código já cadastrado para outro produto.") from None
        raise
    session.refresh(produto)
    return produto


@router.get("", response_model=list[ProdutoRead])
def listar(session: Session = Depends(get_session)):
    return session.exec(select(Produto).order_by(Produto.codigo)).all()


@router.post("", response_model=ProdutoRead, status_code=201)
def criar(data: ProdutoCreate, session: Session = Depends(get_session)):
    return salvar(session, Produto.model_validate(data))


@router.put("/{produto_id}", response_model=ProdutoRead)
def atualizar(produto_id: int, data: ProdutoUpdate, session: Session = Depends(get_session)):
    produto = session.execute(
        update(Produto)
        .where(Produto.id == produto_id)
        .values(saldo=Produto.saldo)
        .returning(Produto)
    ).scalar_one_or_none()
    if produto is None:
        raise HTTPException(404, "Produto não encontrado.")
    if (
        produto.unidade != data.unidade
        and session.exec(
            select(MovimentacaoEstoque.id).where(
                MovimentacaoEstoque.produto_id == produto_id,
                MovimentacaoEstoque.ordem_id.is_not(None),
            )
        ).first()
        is not None
    ):
        raise HTTPException(409, "A unidade está vinculada a ordens de produção.")
    produto.sqlmodel_update(data)
    return salvar(session, produto)
