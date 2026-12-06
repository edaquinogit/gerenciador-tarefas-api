from collections import Counter
from datetime import datetime
from uuid import uuid4

import streamlit as st

from frontend.services.task_service import APIError
from frontend.views.ordens import FUSO
from frontend.views.produtos import UNIDADES


def formulario(service, token, report_error):
    chave = "apontamento_pendente"
    pendente = st.session_state.get(chave)
    if pendente:
        st.warning(
            f"Confirmação pendente para {pendente['quantidade']} "
            f"{UNIDADES[pendente['unidade']].lower()} de {pendente['produto']}."
        )
        if not st.button("Reenviar registro"):
            return
    else:
        versao = st.session_state.get("versao_apontamento", 0)
        with st.form(f"registrar_producao_{versao}"):
            produto = st.text_input("Produto ou atividade", max_chars=150)
            quantidade = st.number_input(
                "Quantidade produzida", min_value=1, max_value=1_000_000, step=1
            )
            unidade = st.selectbox("Unidade da produção", list(UNIDADES), format_func=UNIDADES.get)
            if not st.form_submit_button("Registrar produção"):
                return
        if not produto.strip():
            st.error("Informe o produto ou a atividade.")
            return
        pendente = {
            "produto": produto.strip(),
            "quantidade": quantidade,
            "unidade": unidade,
            "request_id": str(uuid4()),
        }
        st.session_state[chave] = pendente
    try:
        service.registrar_producao(pendente, token)
    except APIError as error:
        if error.status_code is None or error.status_code >= 500:
            st.session_state.flash = str(error)
            st.rerun()
        if error.status_code in {403, 409, 422}:
            st.session_state.pop(chave, None)
        report_error(error)
        return

    st.session_state.pop(chave, None)
    st.session_state["versao_apontamento"] = st.session_state.get("versao_apontamento", 0) + 1
    st.session_state.flash = "Produção registrada."
    st.rerun()


def render_produtividade(service, token, user, report_error):
    st.title("Produtividade")
    admin = user["perfil"] == "ADMIN"
    hoje = datetime.now(FUSO).date()
    if not admin:
        formulario(service, token, report_error)

    dia = st.date_input("Dia da produção", value=hoje, max_value=hoje)
    if not dia:
        return
    if admin:
        st.button("Atualizar produção")
    try:
        registros = service.produtividade(dia, token)
    except APIError as error:
        report_error(error)
        return
    if not registros:
        st.info("Nenhuma produção registrada neste dia.")
        return

    totais = Counter()
    for item in registros:
        totais[(item["usuario_nome"], item["unidade"])] += item["quantidade"]
    if admin:
        st.subheader("Total por funcionário")
        st.dataframe(
            [
                {"Funcionário": nome, "Unidade": UNIDADES[unidade], "Total": quantidade}
                for (nome, unidade), quantidade in sorted(totais.items())
            ],
            hide_index=True,
        )
    else:
        for (_, unidade), quantidade in sorted(totais.items()):
            st.metric(f"Total em {UNIDADES[unidade].lower()}", quantidade)

    st.subheader("Registros do dia")
    linhas = []
    for item in registros:
        linha = {
            "Produto ou atividade": item["produto"],
            "Quantidade": item["quantidade"],
            "Unidade": UNIDADES[item["unidade"]],
        }
        if admin:
            linha["Funcionário"] = item["usuario_nome"]
            linha["Setor"] = item["setor"].replace("_", " ").capitalize()
        linhas.append(linha)
    st.dataframe(linhas, hide_index=True)
