from base64 import b64decode
from binascii import Error as Base64Error
from datetime import timezone
from decimal import Decimal
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased
from sqlmodel import Session, select, update

from backend.models import Material, MovimentoMaterial, NotaMaterial, PosicaoMaterial, Usuario
from backend.schemas.material import MAX_PDF_BYTES, MovimentoCreate, MovimentoRead

SALDO_MAXIMO = 2_147_483_647
ESCALA = 1000


def quantidade_exibida(valor: int) -> Decimal:
    return Decimal(valor) / ESCALA


def ler_movimento(movimento: MovimentoMaterial, tem_anexo: bool) -> MovimentoRead:
    return MovimentoRead(
        **movimento.model_dump(exclude={"variacao", "saldo_resultante", "criado_em"}),
        variacao=quantidade_exibida(movimento.variacao),
        saldo_resultante=quantidade_exibida(movimento.saldo_resultante),
        tem_anexo=tem_anexo,
        criado_em=movimento.criado_em.replace(tzinfo=timezone.utc),
    )


def carregar_pdf(codificado: str | None) -> bytes | None:
    if codificado is None:
        return None
    try:
        conteudo = b64decode(codificado, validate=True)
    except (ValueError, Base64Error):
        raise HTTPException(422, "Anexo da nota inválido.") from None
    if len(conteudo) > MAX_PDF_BYTES or not conteudo.startswith(b"%PDF-"):
        raise HTTPException(422, "Anexe um PDF de até 2 MB.")
    return conteudo


def foi_estornado(session: Session, movimento_id: int) -> bool:
    return (
        session.exec(
            select(MovimentoMaterial.id).where(MovimentoMaterial.estorno_de == movimento_id)
        ).first()
        is not None
    )


def total_devolvido(session: Session, saida_id: int) -> int:
    estorno = aliased(MovimentoMaterial)
    return session.exec(
        select(func.coalesce(func.sum(MovimentoMaterial.variacao), 0))
        .outerjoin(estorno, estorno.estorno_de == MovimentoMaterial.id)
        .where(MovimentoMaterial.origem_id == saida_id, estorno.id.is_(None))
    ).one()


def calcular_variacao(
    session: Session, posicao: PosicaoMaterial, dados: MovimentoCreate, quantidade: int
) -> int:
    if dados.tipo == "SALDO_INICIAL" and posicao.iniciado:
        raise HTTPException(409, "Registre o saldo inicial antes da primeira movimentação.")

    if dados.tipo == "AJUSTE":
        if posicao.saldo != int(dados.saldo_conferido * ESCALA):
            raise HTTPException(409, "O saldo mudou. Confira o saldo atual e refaça o ajuste.")
        if quantidade == posicao.saldo:
            raise HTTPException(422, "A contagem informada já corresponde ao saldo atual.")
        return quantidade - posicao.saldo

    if dados.referencia_id is not None:
        original = session.get(MovimentoMaterial, dados.referencia_id)
        if original is None:
            raise HTTPException(404, "Movimentação de referência não encontrada.")
        origem = session.get(PosicaoMaterial, original.posicao_id)
        if origem.material_id != posicao.material_id:
            raise HTTPException(404, "Movimentação de referência não pertence ao material.")
        if foi_estornado(session, original.id):
            raise HTTPException(409, "A movimentação de referência já foi estornada.")
        if dados.tipo == "DEVOLUCAO":
            if original.tipo != "SAIDA":
                raise HTTPException(422, "Vincule a devolução a uma saída para corte.")
            if posicao.id != origem.id and posicao.tipo != "RETALHO":
                raise HTTPException(422, "Devolva à posição de origem ou a um retalho cadastrado.")
            if quantidade + total_devolvido(session, original.id) > -original.variacao:
                raise HTTPException(409, "A devolução excede a quantidade restante da saída.")
        else:
            if original.posicao_id != posicao.id or original.tipo == "ESTORNO":
                raise HTTPException(422, "Selecione um lançamento dessa posição para estornar.")
            if original.tipo == "SAIDA" and total_devolvido(session, original.id):
                raise HTTPException(409, "Estorne as devoluções vinculadas antes da saída.")
            return -original.variacao

    return -quantidade if dados.tipo in {"SAIDA", "PERDA"} else quantidade


def movimentar(
    session: Session,
    material_id: int,
    dados: MovimentoCreate,
    usuario: Usuario,
    *,
    solicitacao_id: int | None = None,
) -> MovimentoRead:
    pdf = carregar_pdf(dados.pdf_base64)
    quantidade = int((dados.quantidade or 0) * ESCALA)
    assinatura_dados = dados.model_copy(
        update={
            "quantidade": dados.quantidade.normalize() if dados.quantidade is not None else None,
            "saldo_conferido": (
                dados.saldo_conferido.normalize() if dados.saldo_conferido is not None else None
            ),
        }
    )
    assinatura = sha256(assinatura_dados.model_dump_json().encode()).hexdigest()
    request_id = str(dados.request_id)

    # Serializa também devoluções em posições diferentes do mesmo material.
    unidade = session.execute(
        update(Material)
        .where(Material.id == material_id)
        .values(codigo=Material.codigo)
        .returning(Material.unidade)
    ).scalar_one_or_none()
    if unidade is None:
        raise HTTPException(404, "Material não encontrado.")

    posicao = session.get(PosicaoMaterial, dados.posicao_id)
    if posicao is None or posicao.material_id != material_id:
        raise HTTPException(404, "Posição de estoque não encontrada neste material.")

    existente = session.exec(
        select(MovimentoMaterial).where(MovimentoMaterial.request_id == request_id)
    ).first()
    if existente:
        if (
            existente.assinatura != assinatura
            or existente.usuario_id != usuario.id
            or existente.solicitacao_id != solicitacao_id
        ):
            raise HTTPException(409, "Identificador de envio já utilizado com outros dados.")
        return ler_movimento(existente, pdf is not None)

    if unidade == "un" and quantidade % ESCALA:
        raise HTTPException(422, "Para materiais em unidades, informe um número inteiro.")
    if dados.referencia_id is not None:
        original = session.get(MovimentoMaterial, dados.referencia_id)
        if original is not None and original.solicitacao_id != solicitacao_id:
            raise HTTPException(409, "Movimente a referência na solicitação de material de origem.")
    variacao = calcular_variacao(session, posicao, dados, quantidade)
    novo_saldo = posicao.saldo + variacao
    if novo_saldo < 0:
        raise HTTPException(409, "Saldo insuficiente para esta movimentação.")
    if novo_saldo > SALDO_MAXIMO:
        raise HTTPException(409, "A movimentação supera o limite de saldo da posição.")

    posicao.saldo = novo_saldo
    posicao.iniciado = True
    movimento = MovimentoMaterial(
        posicao_id=posicao.id,
        solicitacao_id=solicitacao_id,
        usuario_id=usuario.id,
        usuario_nome=usuario.username,
        request_id=request_id,
        assinatura=assinatura,
        tipo=dados.tipo,
        variacao=variacao,
        saldo_resultante=novo_saldo,
        motivo=dados.motivo,
        fornecedor=dados.fornecedor,
        nota_fiscal=dados.nota_fiscal,
        destino=dados.destino,
        origem_id=dados.referencia_id if dados.tipo == "DEVOLUCAO" else None,
        estorno_de=dados.referencia_id if dados.tipo == "ESTORNO" else None,
    )
    session.add(movimento)
    try:
        session.flush()
        if pdf is not None:
            session.add(NotaMaterial(movimento_id=movimento.id, pdf=pdf))
        resultado = ler_movimento(movimento, pdf is not None)
        session.commit()
    except IntegrityError:
        session.rollback()
        if (
            session.exec(
                select(MovimentoMaterial.id).where(MovimentoMaterial.request_id == request_id)
            ).first()
            is not None
        ):
            raise HTTPException(
                409, "Identificador de envio já utilizado com outros dados."
            ) from None
        raise
    return resultado
