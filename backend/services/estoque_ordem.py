from datetime import timezone

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, update

from backend.models import (
    Material,
    MovimentacaoEstoque,
    MovimentoMaterial,
    Ordem,
    PosicaoMaterial,
    Produto,
    SolicitacaoMaterial,
    Usuario,
)
from backend.schemas.estoque import MovimentacaoCreate
from backend.schemas.estoque_ordem import (
    AcabadoMovimentoRead,
    AcabadoOrdemCreate,
    AcabadoResumo,
    MaterialResumo,
    MovimentarMaterialOrdem,
    MovimentoMaterialOrdemRead,
    SolicitarMaterial,
)
from backend.schemas.material import MovimentoCreate
from backend.services import estoque, materiais, ordens
from backend.services.visibilidade_ordens import ordens_visiveis


def bloquear_ordem(session: Session, ordem_id: int, usuario: Usuario) -> Ordem:
    ordens.permitir(usuario)
    # O mesmo bloqueio serializa estoque, conferência, expedição e mudanças na ordem.
    ordem = session.execute(
        update(Ordem)
        .where(Ordem.id == ordem_id, ordens_visiveis(usuario))
        .values(versao=Ordem.versao)
        .returning(Ordem)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if ordem is None:
        raise HTTPException(404, "Ordem não encontrada")
    return ordem


def totais_material(movimentos: list[MovimentoMaterial]) -> tuple[int, int]:
    estornados = {item.estorno_de for item in movimentos if item.estorno_de is not None}
    entregue = devolvido = 0
    for item in movimentos:
        if item.id in estornados:
            continue
        if item.tipo == "SAIDA":
            entregue -= item.variacao
        elif item.tipo == "DEVOLUCAO":
            devolvido += item.variacao
    return entregue, devolvido


def resumo_material(
    solicitacao: SolicitacaoMaterial, material: Material, movimentos: list[MovimentoMaterial]
) -> MaterialResumo:
    entregue, devolvido = totais_material(movimentos)
    quantidade = materiais.quantidade_exibida
    return MaterialResumo(
        id=solicitacao.id,
        material_id=material.id,
        codigo=material.codigo,
        descricao=material.descricao,
        unidade=material.unidade,
        solicitada=quantidade(solicitacao.quantidade),
        entregue=quantidade(entregue),
        devolvida=quantidade(devolvido),
        consumo=quantidade(entregue - devolvido),
        usuario_nome=solicitacao.usuario_nome,
        motivo=solicitacao.motivo,
        criado_em=solicitacao.criado_em.replace(tzinfo=timezone.utc),
    )


def listar_materiais(session: Session, ordem_id: int) -> list[MaterialResumo]:
    linhas = session.exec(
        select(SolicitacaoMaterial, Material)
        .join(Material, Material.id == SolicitacaoMaterial.material_id)
        .where(SolicitacaoMaterial.ordem_id == ordem_id)
        .order_by(SolicitacaoMaterial.id)
    ).all()
    agrupados = {solicitacao.id: [] for solicitacao, _ in linhas}
    if agrupados:
        for movimento in session.exec(
            select(MovimentoMaterial).where(MovimentoMaterial.solicitacao_id.in_(agrupados))
        ):
            agrupados[movimento.solicitacao_id].append(movimento)
    return [
        resumo_material(solicitacao, material, agrupados[solicitacao.id])
        for solicitacao, material in linhas
    ]


def solicitar(
    session: Session, ordem_id: int, dados: SolicitarMaterial, usuario: Usuario
) -> MaterialResumo:
    ordens.permitir(usuario, "PRODUCAO")
    ordem = bloquear_ordem(session, ordem_id, usuario)
    request_id = str(dados.request_id)
    quantidade = int(dados.quantidade * materiais.ESCALA)
    anterior = session.exec(
        select(SolicitacaoMaterial).where(SolicitacaoMaterial.request_id == request_id)
    ).first()
    if anterior is not None:
        if (
            anterior.ordem_id != ordem_id
            or anterior.material_id != dados.material_id
            or anterior.usuario_id != usuario.id
            or anterior.quantidade != quantidade
            or anterior.motivo != dados.motivo
        ):
            raise HTTPException(409, "Identificador de envio já utilizado com outros dados.")
        return next(item for item in listar_materiais(session, ordem_id) if item.id == anterior.id)
    if ordem.cancelado_em or ordem.coletado_em or ordem.status == "PRONTO":
        raise HTTPException(409, "A ordem já encerrou a etapa de consumo de materiais.")
    material = session.get(Material, dados.material_id)
    if material is None:
        raise HTTPException(404, "Material não encontrado.")
    if material.unidade == "un" and quantidade % materiais.ESCALA:
        raise HTTPException(422, "Informe uma quantidade inteira para materiais em unidades.")
    solicitacao = SolicitacaoMaterial(
        ordem_id=ordem_id,
        material_id=material.id,
        usuario_id=usuario.id,
        usuario_nome=usuario.username,
        request_id=request_id,
        quantidade=quantidade,
        motivo=dados.motivo,
    )
    try:
        session.add(solicitacao)
        session.flush()
        resultado = resumo_material(solicitacao, material, [])
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            409, "Identificador de envio em conflito. Confira a solicitação."
        ) from None
    return resultado


def ler_vinculo(
    movimento: MovimentoMaterial, posicao: PosicaoMaterial
) -> MovimentoMaterialOrdemRead:
    return MovimentoMaterialOrdemRead(
        id=movimento.id,
        solicitacao_id=movimento.solicitacao_id,
        posicao_id=posicao.id,
        posicao=posicao.codigo,
        lote=posicao.lote,
        tipo=movimento.tipo,
        variacao=materiais.quantidade_exibida(movimento.variacao),
        usuario_nome=movimento.usuario_nome,
        motivo=movimento.motivo,
        origem_id=movimento.origem_id,
        estorno_de=movimento.estorno_de,
        criado_em=movimento.criado_em.replace(tzinfo=timezone.utc),
    )


def extrato_materiais(session: Session, ordem_id: int) -> list[MovimentoMaterialOrdemRead]:
    linhas = session.exec(
        select(MovimentoMaterial, PosicaoMaterial)
        .join(SolicitacaoMaterial, SolicitacaoMaterial.id == MovimentoMaterial.solicitacao_id)
        .join(PosicaoMaterial, PosicaoMaterial.id == MovimentoMaterial.posicao_id)
        .where(SolicitacaoMaterial.ordem_id == ordem_id)
        .order_by(MovimentoMaterial.id)
    )
    return [ler_vinculo(movimento, posicao) for movimento, posicao in linhas]


def movimentar_material(
    session: Session,
    ordem_id: int,
    solicitacao_id: int,
    dados: MovimentarMaterialOrdem,
    usuario: Usuario,
):
    ordem = bloquear_ordem(session, ordem_id, usuario)
    solicitacao = session.get(SolicitacaoMaterial, solicitacao_id)
    if solicitacao is None or solicitacao.ordem_id != ordem_id:
        raise HTTPException(404, "Solicitação de material não encontrada nesta ordem.")
    repetido = session.exec(
        select(MovimentoMaterial.id).where(MovimentoMaterial.request_id == str(dados.request_id))
    ).first()
    if repetido is None and dados.tipo in {"SAIDA", "ESTORNO"}:
        movimentos = session.exec(
            select(MovimentoMaterial).where(MovimentoMaterial.solicitacao_id == solicitacao_id)
        ).all()
        entregue, devolvido = totais_material(movimentos)
        aumento = 0
        if dados.tipo == "SAIDA":
            if ordem.cancelado_em or ordem.coletado_em or ordem.status == "PRONTO":
                raise HTTPException(409, "A ordem já encerrou a etapa de consumo de materiais.")
            aumento = int(dados.quantidade * materiais.ESCALA)
        else:
            devolucao = next(
                (
                    item
                    for item in movimentos
                    if item.id == dados.referencia_id and item.tipo == "DEVOLUCAO"
                ),
                None,
            )
            if devolucao is not None and not materiais.foi_estornado(session, devolucao.id):
                aumento = devolucao.variacao
        if entregue - devolvido + aumento > solicitacao.quantidade:
            raise HTTPException(409, "O consumo excederia a quantidade solicitada.")
    comando = MovimentoCreate(
        **dados.model_dump(),
        destino="Corte" if dados.tipo == "SAIDA" else "",
    )
    return materiais.movimentar(
        session,
        solicitacao.material_id,
        comando,
        usuario,
        solicitacao_id=solicitacao_id,
    )


def movimentos_acabados(session: Session, ordem_id: int) -> list[MovimentacaoEstoque]:
    return list(
        session.exec(
            select(MovimentacaoEstoque)
            .where(MovimentacaoEstoque.ordem_id == ordem_id)
            .order_by(MovimentacaoEstoque.id)
        ).all()
    )


def totais_acabados(movimentos: list[MovimentacaoEstoque]) -> tuple[int, int]:
    estornados = {
        item.corrige_movimentacao_id for item in movimentos if item.corrige_movimentacao_id
    }
    confirmada = sum(
        item.quantidade
        for item in movimentos
        if item.tipo == "ENTRADA" and item.id not in estornados
    )
    expedida = sum(
        item.quantidade for item in movimentos if item.tipo == "SAIDA" and item.id not in estornados
    )
    return confirmada, expedida


def resumo_acabados(session: Session, ordem_id: int) -> AcabadoResumo:
    movimentos = movimentos_acabados(session, ordem_id)
    confirmada, expedida = totais_acabados(movimentos)
    return AcabadoResumo(
        produto_id=movimentos[0].produto_id if movimentos else None,
        confirmada=confirmada,
        expedida=expedida,
        movimentos=[AcabadoMovimentoRead(**item.model_dump()) for item in movimentos],
    )


def movimentar_acabado(
    session: Session, ordem_id: int, dados: AcabadoOrdemCreate, usuario: Usuario
) -> MovimentacaoEstoque:
    estoque.permitir(usuario, "AJUSTE" if dados.tipo == "ESTORNO" else dados.tipo)
    ordem = bloquear_ordem(session, ordem_id, usuario)
    movimentos = movimentos_acabados(session, ordem_id)
    confirmada, expedida = totais_acabados(movimentos)
    repetido = session.exec(
        select(MovimentacaoEstoque.id).where(
            MovimentacaoEstoque.request_id == str(dados.request_id)
        )
    ).first()
    produto = session.execute(
        update(Produto)
        .where(Produto.id == dados.produto_id)
        .values(saldo=Produto.saldo)
        .returning(Produto)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if produto is None:
        raise HTTPException(404, "Produto acabado não encontrado.")
    if movimentos and movimentos[0].produto_id != produto.id:
        raise HTTPException(409, "Esta ordem já está vinculada a outro produto acabado.")

    tipo = dados.tipo
    quantidade = dados.quantidade
    if dados.tipo == "ESTORNO":
        original = next((item for item in movimentos if item.id == dados.estorna_id), None)
        if original is None or original.tipo not in {"ENTRADA", "SAIDA"}:
            raise HTTPException(
                404, "Conferência ou expedição original não encontrada nesta ordem."
            )
        tipo, quantidade = "AJUSTE", -original.variacao
        if repetido is None and original.tipo == "ENTRADA" and confirmada + quantidade < expedida:
            raise HTTPException(409, "Estorne a expedição correspondente antes da conferência.")
    elif repetido is None:
        if ordem.cancelado_em:
            raise HTTPException(409, "Ordem cancelada.")
        if produto.unidade != ordem.unidade:
            raise HTTPException(422, "A unidade do produto deve corresponder à unidade da ordem.")
        if dados.tipo == "ENTRADA":
            if ordem.status not in {"COSTURANDO", "PRONTO"}:
                raise HTTPException(409, "Confirme peças após o início da costura.")
            if confirmada + quantidade > ordem.quantidade:
                raise HTTPException(409, "A conferência excede a quantidade da ordem.")
        elif expedida + quantidade > confirmada:
            raise HTTPException(409, "A expedição excede a quantidade conferida nesta ordem.")

    comando = MovimentacaoCreate(
        request_id=dados.request_id,
        tipo=tipo,
        quantidade=quantidade,
        motivo=dados.motivo,
        corrige_movimentacao_id=dados.estorna_id,
    )
    return estoque.movimentar(
        session,
        produto.id,
        comando,
        usuario,
        ordem_id=ordem.id,
        destino=dados.destino or None,
        referencia_pedido=dados.referencia_pedido or None,
    )
