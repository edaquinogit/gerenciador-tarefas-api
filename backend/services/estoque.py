from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, update

from backend.models import MovimentacaoEstoque, Produto, Usuario
from backend.schemas.estoque import MovimentacaoCreate

SALDO_MAXIMO = 2_147_483_647


def permitir(usuario: Usuario, tipo: str | None = None):
    if usuario.perfil == "ADMIN":
        return
    if usuario.setor != "COLETA_EMBALAGEM" or tipo not in {None, "ENTRADA", "SAIDA"}:
        raise HTTPException(403, "Seu perfil não tem permissão para esta operação de estoque.")


def buscar_produto(session: Session, produto_id: int) -> Produto:
    produto = session.get(Produto, produto_id)
    if produto is None:
        raise HTTPException(404, "Produto não encontrado.")
    return produto


def movimentar(
    session: Session,
    produto_id: int,
    dados: MovimentacaoCreate,
    usuario: Usuario,
    *,
    ordem_id: int | None = None,
    destino: str | None = None,
    referencia_pedido: str | None = None,
) -> MovimentacaoEstoque:
    permitir(usuario, dados.tipo)
    valores = dados.model_dump(mode="json") | {
        "ordem_id": ordem_id,
        "destino": destino,
        "referencia_pedido": referencia_pedido,
    }
    usuario_id = usuario.id
    usuario_nome = usuario.username

    def reenvio():
        movimento = session.exec(
            select(MovimentacaoEstoque).where(
                MovimentacaoEstoque.request_id == valores["request_id"]
            )
        ).first()
        if movimento and (
            movimento.produto_id != produto_id
            or movimento.usuario_id != usuario_id
            or any(getattr(movimento, campo) != valor for campo, valor in valores.items())
        ):
            raise HTTPException(409, "Identificador de envio já utilizado com outros dados.")
        return movimento

    if movimento := reenvio():
        return movimento

    variacao = -dados.quantidade if dados.tipo in {"SAIDA", "PERDA"} else dados.quantidade
    if dados.corrige_movimentacao_id is not None:
        original = session.get(MovimentacaoEstoque, dados.corrige_movimentacao_id)
        if original is None or original.produto_id != produto_id:
            raise HTTPException(404, "Movimentação original não encontrada neste produto.")
        if original.ordem_id != ordem_id:
            raise HTTPException(409, "Estorne o lançamento na ordem de produção de origem.")
        if variacao != -original.variacao:
            raise HTTPException(422, "A correção deve inverter a quantidade do movimento original.")

    saldo_minimo = max(0, -variacao)
    saldo_maximo = SALDO_MAXIMO - max(0, variacao)
    # A condição é avaliada no UPDATE para que baixas concorrentes usem o saldo vigente.
    comando = update(Produto).where(
        Produto.id == produto_id,
        Produto.ativo.is_(True),
        Produto.saldo.between(saldo_minimo, saldo_maximo),
    )
    if dados.tipo == "SALDO_INICIAL":
        comando = comando.where(Produto.estoque_iniciado.is_(False))
    saldo = session.execute(
        comando.values(saldo=Produto.saldo + variacao, estoque_iniciado=True).returning(
            Produto.saldo
        )
    ).scalar_one_or_none()
    if saldo is None:
        session.rollback()
        if movimento := reenvio():
            return movimento
        produto = buscar_produto(session, produto_id)
        if not produto.ativo:
            raise HTTPException(409, "Produto inativo.")
        if dados.tipo == "SALDO_INICIAL" and produto.estoque_iniciado:
            raise HTTPException(409, "O saldo inicial só pode ser registrado antes de movimentar.")
        if produto.saldo + variacao < 0:
            raise HTTPException(409, "Saldo insuficiente para esta movimentação.")
        raise HTTPException(409, "Movimentação recusada. Confira o saldo atual e tente novamente.")

    movimento = MovimentacaoEstoque(
        **valores,
        produto_id=produto_id,
        usuario_id=usuario_id,
        usuario_nome=usuario_nome,
        variacao=variacao,
        saldo_resultante=saldo,
    )
    session.add(movimento)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if existente := reenvio():
            return existente
        if (
            dados.corrige_movimentacao_id is not None
            and session.exec(
                select(MovimentacaoEstoque.id).where(
                    MovimentacaoEstoque.corrige_movimentacao_id == dados.corrige_movimentacao_id
                )
            ).first()
            is not None
        ):
            raise HTTPException(409, "Movimentação original já corrigida.") from None
        raise
    session.refresh(movimento)
    return movimento
