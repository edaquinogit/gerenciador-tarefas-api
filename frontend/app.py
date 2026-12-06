import os

import streamlit as st
from dotenv import load_dotenv

from frontend.services.task_service import APIError, TaskService
from frontend.session import logout, persist_state, recover_session, sync_session
from frontend.views.admin import render_admin
from frontend.views.avisos import render_avisos
from frontend.views.conta import render_conta
from frontend.views.estoque import render_estoque
from frontend.views.materiais import render_materiais
from frontend.views.ordens import abrir_detalhes, render_ordens
from frontend.views.painel import render_painel
from frontend.views.produtividade import render_produtividade
from frontend.views.produtos import render_produtos
from frontend.views.visual import aplicar_estilo

load_dotenv()
service = TaskService(os.getenv("API_URL", "http://127.0.0.1:8000"))
st.set_page_config(page_title="Gerenciador de Tarefas", page_icon="📋", layout="centered")
aplicar_estilo()


if os.getenv("PILOT_MODE") == "true":
    st.warning("AMBIENTE DE TESTE — use somente dados fictícios.")


def clear_session():
    logout(service)


def report_error(error: APIError):
    if error.status_code == 401 and st.session_state.get("access_token"):
        recover_session()
    st.error(str(error))


def main():
    try:
        sync_session(service)
    except APIError as error:
        report_error(error)
        st.stop()
    if error := st.session_state.pop("logout_error", None):
        st.error(error)
    if message := st.session_state.pop("flash", None):
        st.info(message)

    if not st.session_state.get("access_token"):
        st.title("Gerenciador de Tarefas")
        st.caption("Acompanhe a produção, do pedido à coleta.")
        with st.form("login", clear_on_submit=True):
            username = st.text_input("Usuário")
            password = st.text_input("Senha", type="password")
            if st.form_submit_button("Entrar"):
                try:
                    result = service.login(username, password)
                    st.session_state.access_token = result["access_token"]
                    st.session_state.username = username
                    st.session_state.browser_code = result.get("browser_code")
                    st.session_state.browser_session_id = result.get("session_id")
                    st.rerun()
                except APIError as error:
                    report_error(error)
        st.caption("Para criar uma conta, solicite acesso ao responsável pelo sistema.")
        st.stop()

    token = st.session_state.access_token
    try:
        user = service.me(token)
        st.session_state["session_user"] = user["id"]
    except APIError as error:
        report_error(error)
        if st.button("Tentar novamente"):
            st.rerun()
        st.stop()

    st.set_page_config(layout="wide")
    acesso_estoque = user["perfil"] == "ADMIN" or user["setor"] == "COLETA_EMBALAGEM"
    if user["perfil"] == "ADMIN":
        if st.button("Painel de produção", key="abrir_painel", type="primary"):
            st.session_state["pagina_principal"] = "Painel de produção"

    acesso_produtividade = user["perfil"] == "ADMIN" or (
        user["perfil"] == "FUNCIONARIO" and user["setor"] == "PRODUCAO"
    )

    with st.sidebar:
        st.markdown("### Produção e tarefas")
        st.caption("Pedidos · Produção · Coleta")
        st.divider()
        st.write(f"Usuário: {user['username']}")
        st.caption("Administrador" if user["perfil"] == "ADMIN" else "Funcionário")
        nomes = {
            "SOLICITACAO": "Solicitação",
            "PRODUCAO": "Produção",
            "COLETA_EMBALAGEM": "Coleta e embalagem",
        }
        if user["perfil"] == "FUNCIONARIO":
            st.caption(f"Setor: {nomes.get(user['setor'], 'Aguardando definição')}")
        options = ["Minha conta"]
        if user["perfil"] == "ADMIN" or user["setor"] in nomes:
            options.insert(0, "Ordens de produção")
        if user["perfil"] == "ADMIN":
            options.insert(0, "Funcionários e setores")
            options.extend(["Painel de produção", "Produtos"])
        if acesso_produtividade:
            options.append("Produtividade")
        if acesso_estoque:
            options.append("Estoque")
        if st.session_state.get("pagina_principal") not in options:
            st.session_state["pagina_principal"] = options[0]
        page = st.radio("Menu", options, key="pagina_principal")
        st.button("Sair", on_click=clear_session)

    st.caption(
        "ÁREA DE TRABALHO · "
        + (
            "Administração"
            if user["perfil"] == "ADMIN"
            else nomes.get(user["setor"], "Funcionário")
        )
    )
    if user["perfil"] == "ADMIN" or user["setor"] in nomes:
        render_avisos(service, token, report_error, user=user)

    if page == "Painel de produção" and user["perfil"] == "ADMIN":
        render_painel(service, token, user, report_error)
    elif page == "Ordens de produção":
        render_ordens(service, token, user, report_error)
    elif page == "Funcionários e setores":
        render_admin(service, token, report_error)
    elif page == "Produtos" and user["perfil"] == "ADMIN":
        render_produtos(service, token, report_error)
    elif page == "Estoque" and acesso_estoque:
        secao = "Produtos acabados"
        if user["perfil"] == "ADMIN":
            secao = st.radio("Área do estoque", ["Produtos acabados", "Materiais"], horizontal=True)
        if secao == "Materiais":
            render_materiais(service, token, user, report_error)
        else:
            render_estoque(service, token, user, report_error)
    elif page == "Produtividade" and acesso_produtividade:
        render_produtividade(service, token, user, report_error)
    elif page == "Minha conta":
        render_conta(service, token, user, report_error)
    if user["perfil"] == "FUNCIONARIO" and not user["setor"]:
        st.warning("Seu setor ainda não foi definido. Solicite a classificação ao administrador.")
    if ident := st.session_state.get("ordem_detalhe"):
        abrir_detalhes(service, token, report_error, ident)


try:
    main()
finally:
    persist_state(service)
