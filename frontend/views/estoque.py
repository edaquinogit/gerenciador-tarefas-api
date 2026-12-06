from datetime import datetime, timezone
from uuid import uuid4

import streamlit as st

from frontend.services.task_service import APIError
from frontend.views.ordens import horario
from frontend.views.produtos import UNIDADES

TIPOS = {
    "SALDO_INICIAL": "Saldo inicial",
    "ENTRADA": "Entrada",
    "SAIDA": "Saída por expedição",
    "PERDA": "Perda",
    "AJUSTE": "Ajuste",
}
TAMANHO_PAGINA = 20


def identificacao(produto):
    variacao = " · ".join(filter(None, (produto["tamanho"], produto["cor"])))
    return " — ".join(filter(None, (produto["codigo"], produto["descricao"], variacao)))


def enviar(service, token, produto_id, payload, chave, report_error):
    try:
        resultado = service.movimentar_estoque(produto_id, payload, token)
    except APIError as error:
        if error.status_code is None or error.status_code >= 500:
            st.session_state.flash = str(error)
            st.rerun()
        if error.status_code in {400, 403, 404, 409, 422}:
            st.session_state.pop(f"{chave}_pendente", None)
        report_error(error)
        return
    st.session_state.pop(f"{chave}_pendente", None)
    st.session_state[f"{chave}_paginas"] = [None]
    st.session_state[f"{chave}_form"] = st.session_state.get(f"{chave}_form", 0) + 1
    st.session_state.flash = (
        f"Movimentação registrada. Saldo após o lançamento: {resultado['saldo_resultante']}."
    )
    st.rerun()


def render_movimentacao(service, token, produto, admin, chave, report_error):
    if pendente := st.session_state.get(f"{chave}_pendente"):
        st.warning(
            f"Confirmação pendente: {TIPOS[pendente['tipo']]} ({pendente['quantidade']}). "
            "Reenvie para confirmar o lançamento sem duplicá-lo."
        )
        if st.button("Reenviar movimentação", key=f"{chave}_reenviar"):
            enviar(service, token, produto["id"], pendente, chave, report_error)
        return
    if not produto["ativo"]:
        st.info("Produto inativo. O extrato continua disponível.")
        return

    tipos = ["ENTRADA", "SAIDA"]
    if admin:
        tipos.extend(["PERDA", "AJUSTE"])
        if not produto["estoque_iniciado"]:
            tipos.insert(0, "SALDO_INICIAL")

    st.subheader("Registrar movimentação")
    formulario = f"{chave}_formulario_{st.session_state.get(f'{chave}_form', 0)}"
    tipo = st.selectbox(
        "Tipo de movimentação", tipos, format_func=TIPOS.get, key=f"{formulario}_tipo"
    )
    ajuste = tipo == "AJUSTE"
    minimo = -1_000_000 if ajuste else int(tipo != "SALDO_INICIAL")
    with st.form(f"{formulario}_{tipo}"):
        quantidade = st.number_input(
            "Quantidade",
            min_value=minimo,
            max_value=1_000_000,
            value=max(minimo, 0),
            step=1,
            help="Use um valor positivo para somar ou negativo para baixar." if ajuste else None,
        )
        motivo = st.text_input("Motivo", max_chars=500)
        referencia = (
            st.number_input(
                "Nº do movimento a estornar (opcional)", min_value=1, value=None, step=1
            )
            if ajuste
            else None
        )
        if not st.form_submit_button("Registrar movimentação"):
            return

    if not motivo.strip():
        st.error("Informe o motivo da movimentação.")
        return
    if ajuste and quantidade == 0:
        st.error("Informe uma quantidade diferente de zero para o ajuste.")
        return
    payload = {
        "request_id": str(uuid4()),
        "tipo": tipo,
        "quantidade": quantidade,
        "motivo": motivo.strip(),
        "corrige_movimentacao_id": referencia,
    }
    st.session_state[f"{chave}_pendente"] = payload
    enviar(service, token, produto["id"], payload, chave, report_error)


def render_extrato(service, token, produto_id, chave, report_error):
    st.subheader("Extrato")
    chave_paginas = f"{chave}_paginas"
    cursores = st.session_state.get(chave_paginas, [None])
    params = {"limite": TAMANHO_PAGINA + 1}
    if cursores[-1] is not None:
        params["antes_de"] = cursores[-1]
    try:
        movimentos = service.extrato_estoque(produto_id, token, **params)
    except APIError as error:
        report_error(error)
        return
    if not movimentos:
        st.info("Nenhuma movimentação registrada.")
        return

    linhas = []
    for movimento in movimentos[:TAMANHO_PAGINA]:
        registrado = datetime.fromisoformat(movimento["criado_em"])
        if registrado.tzinfo is None:
            registrado = registrado.replace(tzinfo=timezone.utc)
        linhas.append(
            {
                "Nº": movimento["id"],
                "Data": horario(registrado.isoformat()),
                "Tipo": TIPOS[movimento["tipo"]],
                "Variação": f"{movimento['variacao']:+d}",
                "Saldo": movimento["saldo_resultante"],
                "Responsável": movimento["usuario_nome"],
                "Motivo": movimento["motivo"],
                "Estorno de": movimento["corrige_movimentacao_id"],
                "Ordem": movimento.get("ordem_id"),
                "Destino": movimento.get("destino"),
                "Pedido": movimento.get("referencia_pedido"),
            }
        )
    st.dataframe(linhas, hide_index=True)
    anterior, seguinte = st.columns(2)
    if anterior.button("Mais recentes", key=f"{chave}_anterior", disabled=len(cursores) == 1):
        st.session_state[chave_paginas] = cursores[:-1]
        st.rerun()
    if seguinte.button(
        "Mais antigas", key=f"{chave}_seguinte", disabled=len(movimentos) <= TAMANHO_PAGINA
    ):
        st.session_state[chave_paginas] = [*cursores, movimentos[TAMANHO_PAGINA - 1]["id"]]
        st.rerun()


def render_estoque(service, token, user, report_error):
    st.title("Estoque")
    try:
        produtos = service.saldos_estoque(token)
    except APIError as error:
        report_error(error)
        return
    if not produtos:
        st.info("O estoque ainda não tem produtos cadastrados.")
        return

    busca, filtro = st.columns(2)
    termo = busca.text_input("Buscar por código ou descrição").strip().casefold()
    categorias = sorted({produto["categoria"] for produto in produtos}, key=str.casefold)
    categoria = filtro.selectbox(
        "Categoria", [None, *categorias], format_func=lambda valor: valor or "Todas"
    )
    filtrados = {
        produto["id"]: produto
        for produto in produtos
        if (categoria is None or produto["categoria"] == categoria)
        and termo in f"{produto['codigo']} {produto['descricao']}".casefold()
    }
    if not filtrados:
        st.info("Nenhum produto corresponde aos filtros.")
        return

    st.dataframe(
        [
            {
                "Código": produto["codigo"],
                "Produto": produto["descricao"],
                "Tamanho": produto["tamanho"],
                "Cor": produto["cor"],
                "Categoria": produto["categoria"],
                "Saldo": produto["saldo"],
                "Unidade": UNIDADES[produto["unidade"]],
                "Situação": "Ativo" if produto["ativo"] else "Inativo",
            }
            for produto in filtrados.values()
        ],
        hide_index=True,
    )
    selecionado = st.selectbox(
        "Produto para movimentar ou consultar",
        list(filtrados),
        format_func=lambda ident: identificacao(filtrados[ident]),
    )
    produto = filtrados[selecionado]
    chave = f"estoque_{user['id']}_{selecionado}"
    st.metric("Saldo atual", f"{produto['saldo']} {UNIDADES[produto['unidade']].lower()}")
    render_movimentacao(service, token, produto, user["perfil"] == "ADMIN", chave, report_error)
    render_extrato(service, token, selecionado, chave, report_error)
