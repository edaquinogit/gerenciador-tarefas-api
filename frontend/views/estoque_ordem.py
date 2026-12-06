from decimal import Decimal, InvalidOperation
from functools import partial
from uuid import uuid4

import streamlit as st

from frontend.services.task_service import APIError

MATERIAL_ACOES = {
    "SAIDA": "Entregar ao corte",
    "DEVOLUCAO": "Registrar devolução",
    "ESTORNO": "Estornar material",
}
ACABADO_ACOES = {
    "ENTRADA": "Conferir peças prontas",
    "SAIDA": "Expedir",
    "ESTORNO": "Estornar conferência ou expedição",
}
NOMES_MOVIMENTOS = {
    "ENTRADA": "Conferência",
    "SAIDA": "Expedição",
    "AJUSTE": "Estorno",
    "DEVOLUCAO": "Devolução",
    "ESTORNO": "Estorno",
}


def quantidade(texto, unidade):
    try:
        valor = Decimal(texto.strip().replace(",", "."))
        limite = Decimal("1" if unidade == "un" else "0.001")
        if (
            valor.is_finite()
            and 0 < valor <= Decimal("2147483.647")
            and valor == valor.quantize(limite)
        ):
            return format(valor, "f")
    except InvalidOperation:
        pass
    st.error(
        "Informe uma quantidade maior que zero. Use um inteiro para unidades e até três casas decimais para medidas."
    )
    return None


def exibir_quantidade(valor):
    return format(Decimal(valor), "f").replace(".", ",")


def enviar(acao, dados, token, chave, mensagem, report_error):
    pendente = st.session_state.get(chave)
    if pendente is None or pendente[0] != dados:
        pendente = (dados, str(uuid4()))
        st.session_state[chave] = pendente
    try:
        acao({**dados, "request_id": pendente[1]}, token)
    except APIError as error:
        if error.status_code in {400, 403, 404, 409, 422}:
            st.session_state.pop(chave, None)
        report_error(error)
        return
    st.session_state.pop(chave, None)
    st.session_state.flash = mensagem
    st.rerun()


def solicitar_material(service, token, ordem_id, chave, report_error):
    catalogo = {item["id"]: item for item in service.catalogo_material_ordem(ordem_id, token)}
    if not catalogo:
        st.info("Cadastre os materiais no Estoque para começar.")
        return
    with st.form(f"{chave}_solicitacao", clear_on_submit=False):
        material_id = st.selectbox(
            "Material para solicitar",
            list(catalogo),
            format_func=lambda ident: f"{catalogo[ident]['codigo']} · {catalogo[ident]['descricao']} ({catalogo[ident]['unidade']})",
        )
        texto = st.text_input("Quantidade solicitada", max_chars=20)
        motivo = st.text_input("Motivo da solicitação", max_chars=500)
        if not st.form_submit_button("Solicitar material"):
            return
    if not motivo.strip():
        st.error("Informe o motivo da solicitação.")
        return
    valor = quantidade(texto, catalogo[material_id]["unidade"])
    if valor is not None:
        enviar(
            partial(service.solicitar_material_ordem, ordem_id),
            {"material_id": material_id, "quantidade": valor, "motivo": motivo.strip()},
            token,
            f"{chave}_solicitacao_envio",
            "Solicitação registrada.",
            report_error,
        )


def movimentar_material(service, token, ordem, chave, pedidos, extrato, report_error):
    ordem_id = ordem["id"]
    itens = {item["id"]: item for item in pedidos}
    pedido_id = st.selectbox(
        "Solicitação para movimentar",
        list(itens),
        format_func=lambda ident: f"#{ident} · {itens[ident]['codigo']} · {itens[ident]['descricao']}",
        key=f"{chave}_pedido",
    )
    pedido = itens[pedido_id]
    posicoes = {
        item["id"]: item for item in service.posicoes_material(pedido["material_id"], token)
    }
    if not posicoes:
        st.info("Cadastre um rolo ou uma posição no Estoque.")
        return
    tipos = ["DEVOLUCAO", "ESTORNO"]
    if ordem["status"] != "PRONTO" and not (ordem["coletado_em"] or ordem["cancelado_em"]):
        tipos.insert(0, "SAIDA")
    tipo = st.selectbox(
        "Movimentação de material",
        tipos,
        format_func=MATERIAL_ACOES.get,
        key=f"{chave}_material_tipo",
    )
    estornados = {item["estorno_de"] for item in extrato if item["estorno_de"] is not None}
    candidatos = {
        item["id"]: item
        for item in extrato
        if item["solicitacao_id"] == pedido_id
        and item["id"] not in estornados
        and (item["tipo"] == "SAIDA" if tipo == "DEVOLUCAO" else item["tipo"] != "ESTORNO")
    }
    if tipo != "SAIDA" and not candidatos:
        st.info("Esta solicitação ainda não tem lançamentos elegíveis para essa operação.")
        return
    referencia_id = None
    permitidas = list(posicoes)
    if tipo != "SAIDA":
        item_id = st.selectbox(
            "Movimentação de origem",
            list(candidatos),
            format_func=lambda ident: f"#{ident} · {candidatos[ident]['posicao']} · {exibir_quantidade(candidatos[ident]['variacao'])} {pedido['unidade']}",
            key=f"{chave}_origem_{pedido_id}_{tipo}",
        )
        referencia_id = item_id
        origem = candidatos[item_id]["posicao_id"]
        permitidas = [origem]
        if tipo == "DEVOLUCAO":
            permitidas.extend(
                ident
                for ident, item in posicoes.items()
                if ident != origem and item["tipo"] == "RETALHO"
            )
    with st.form(f"{chave}_material_{pedido_id}_{tipo}"):
        posicao = st.selectbox(
            "Rolo ou posição do material",
            permitidas,
            format_func=lambda ident: f"{posicoes[ident]['codigo']} · {posicoes[ident]['localizacao']} · saldo {exibir_quantidade(posicoes[ident]['saldo'])} {pedido['unidade']}",
        )
        texto = (
            st.text_input(f"Quantidade movimentada ({pedido['unidade']})", max_chars=20)
            if tipo != "ESTORNO"
            else ""
        )
        motivo = st.text_input("Motivo da movimentação de material", max_chars=500)
        if not st.form_submit_button(MATERIAL_ACOES[tipo]):
            return
    if not motivo.strip():
        st.error("Informe o motivo da movimentação.")
        return
    valor = quantidade(texto, pedido["unidade"]) if tipo != "ESTORNO" else None
    if tipo != "ESTORNO" and valor is None:
        return
    enviar(
        partial(service.movimentar_material_ordem, ordem_id, pedido_id),
        {
            "tipo": tipo,
            "posicao_id": posicao,
            "quantidade": valor,
            "motivo": motivo.strip(),
            "referencia_id": referencia_id,
        },
        token,
        f"{chave}_material_envio",
        "Movimentação de material registrada.",
        report_error,
    )


def render_materiais(service, token, usuario, ordem, chave, report_error):
    st.subheader("Materiais da ordem")
    ident = ordem["id"]
    pedidos = service.materiais_ordem(ident, token)
    extrato = service.extrato_material_ordem(ident, token) if pedidos else []
    if pedidos:
        st.dataframe(
            [
                {
                    "Solicitação": item["id"],
                    "Material": f"{item['codigo']} · {item['descricao']}",
                    "Unidade": item["unidade"],
                    "Solicitado": exibir_quantidade(item["solicitada"]),
                    "Entregue": exibir_quantidade(item["entregue"]),
                    "Devolvido": exibir_quantidade(item["devolvida"]),
                    "Consumo líquido": exibir_quantidade(item["consumo"]),
                    "Solicitante": item["usuario_nome"],
                    "Motivo": item["motivo"],
                }
                for item in pedidos
            ],
            hide_index=True,
        )
    else:
        st.info("Nenhum material solicitado.")
    if extrato:
        st.dataframe(
            [
                {
                    "Movimento": item["id"],
                    "Solicitação": item["solicitacao_id"],
                    "Rolo ou posição": item["posicao"],
                    "Lote": item["lote"],
                    "Tipo": "Entrega"
                    if item["tipo"] == "SAIDA"
                    else NOMES_MOVIMENTOS[item["tipo"]],
                    "Variação": exibir_quantidade(item["variacao"]),
                    "Responsável": item["usuario_nome"],
                    "Origem": item["origem_id"] or item["estorno_de"],
                }
                for item in extrato
            ],
            hide_index=True,
        )
    admin = usuario["perfil"] == "ADMIN"
    if (
        (admin or usuario["setor"] == "PRODUCAO")
        and ordem["status"] != "PRONTO"
        and not (ordem["cancelado_em"] or ordem["coletado_em"])
    ):
        solicitar_material(service, token, ident, chave, report_error)
    if admin and pedidos:
        movimentar_material(service, token, ordem, chave, pedidos, extrato, report_error)


def movimentar_acabado(service, token, ordem, dados, chave, admin, report_error):
    tipos = []
    if not ordem["cancelado_em"]:
        if (
            ordem["status"] in {"COSTURANDO", "PRONTO"}
            and dados["confirmada"] < ordem["quantidade"]
        ):
            tipos.append("ENTRADA")
        if dados["expedida"] < dados["confirmada"]:
            tipos.append("SAIDA")
    estornados = {
        item["corrige_movimentacao_id"]
        for item in dados["movimentos"]
        if item["corrige_movimentacao_id"]
    }
    originais = {
        item["id"]: item
        for item in dados["movimentos"]
        if item["tipo"] in {"ENTRADA", "SAIDA"} and item["id"] not in estornados
    }
    if admin and originais:
        tipos.append("ESTORNO")
    if not tipos:
        return
    produtos = {
        item["id"]: item
        for item in service.saldos_estoque(token)
        if (dados["produto_id"] == item["id"] or (dados["produto_id"] is None and item["ativo"]))
        and item["unidade"] == ordem["unidade"]
    }
    if not produtos:
        st.info("Cadastre um produto acabado com a mesma unidade da ordem.")
        return
    tipo = st.selectbox(
        "Movimentação de produto acabado",
        tipos,
        format_func=ACABADO_ACOES.get,
        key=f"{chave}_acabado_tipo",
    )
    with st.form(f"{chave}_acabado_{tipo}"):
        produto_id = st.selectbox(
            "Produto acabado",
            list(produtos),
            format_func=lambda ident: f"{produtos[ident]['codigo']} · {produtos[ident]['descricao']}",
        )
        valor = (
            st.number_input("Quantidade de peças ou kits", min_value=1, step=1)
            if tipo != "ESTORNO"
            else None
        )
        origem = (
            st.selectbox(
                "Conferência ou expedição de origem",
                list(originais),
                format_func=lambda ident: f"#{ident} · {NOMES_MOVIMENTOS[originais[ident]['tipo']]} · {originais[ident]['quantidade']}",
            )
            if tipo == "ESTORNO"
            else None
        )
        destino = st.text_input("Destino da expedição", max_chars=120) if tipo == "SAIDA" else ""
        pedido = (
            st.text_input("Referência do pedido (opcional)", max_chars=120)
            if tipo == "SAIDA"
            else ""
        )
        motivo = st.text_input("Motivo da movimentação de produto acabado", max_chars=500)
        if not st.form_submit_button(ACABADO_ACOES[tipo]):
            return
    if not motivo.strip() or (tipo == "SAIDA" and not destino.strip()):
        st.error("Informe o motivo e, para expedição, o destino.")
        return
    enviar(
        partial(service.movimentar_acabado_ordem, ordem["id"]),
        {
            "tipo": tipo,
            "produto_id": produto_id,
            "quantidade": valor,
            "estorna_id": origem,
            "destino": destino.strip(),
            "referencia_pedido": pedido.strip(),
            "motivo": motivo.strip(),
        },
        token,
        f"{chave}_acabado_envio",
        "Movimentação de produto acabado registrada.",
        report_error,
    )


def render_estoque_ordem(service, token, usuario, ordem, report_error):
    chave = f"estoque_ordem_{usuario['id']}_{ordem['id']}"
    try:
        render_materiais(service, token, usuario, ordem, chave, report_error)
        st.subheader("Conferência e expedição")
        dados = service.acabados_ordem(ordem["id"], token)
        unidade = "peças" if ordem["unidade"] == "pecas" else "kits"
        conferidas, expedidas, disponiveis = st.columns(3)
        conferidas.metric("Conferidos", f"{dados['confirmada']} de {ordem['quantidade']} {unidade}")
        expedidas.metric("Expedidos", f"{dados['expedida']} {unidade}")
        disponiveis.metric("Saldo da ordem", f"{dados['confirmada'] - dados['expedida']} {unidade}")
        if dados["movimentos"]:
            st.dataframe(
                [
                    {
                        "Movimento": item["id"],
                        "Tipo": NOMES_MOVIMENTOS[item["tipo"]],
                        "Variação": item["variacao"],
                        "Responsável": item["usuario_nome"],
                        "Destino": item["destino"],
                        "Pedido": item["referencia_pedido"],
                        "Estorno de": item["corrige_movimentacao_id"],
                    }
                    for item in dados["movimentos"]
                ],
                hide_index=True,
            )
        admin = usuario["perfil"] == "ADMIN"
        if admin or usuario["setor"] == "COLETA_EMBALAGEM":
            movimentar_acabado(service, token, ordem, dados, chave, admin, report_error)
    except APIError as error:
        report_error(error)
