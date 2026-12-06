import streamlit as st

from frontend.services.task_service import APIError

UNIDADES = {"pecas": "Peças", "kits": "Kits"}


def formulario_produto(service, token, report_error, produto=None):
    dados = produto or {}
    with st.form(f"cadastro_produto_{dados.get('id', 'novo')}"):
        codigo = st.text_input("Código interno", dados.get("codigo", ""), max_chars=64)
        descricao = st.text_input("Descrição", dados.get("descricao", ""), max_chars=150)
        categoria = st.text_input("Categoria", dados.get("categoria", ""), max_chars=80)
        unidade = st.selectbox(
            "Unidade",
            list(UNIDADES),
            index=list(UNIDADES).index(dados.get("unidade", "pecas")),
            format_func=UNIDADES.get,
        )
        tamanho = st.text_input("Tamanho", dados.get("tamanho", ""), max_chars=50)
        cor = st.text_input("Cor", dados.get("cor", ""), max_chars=50)
        ativo = st.checkbox("Produto ativo", value=dados["ativo"]) if produto else True
        if not st.form_submit_button("Salvar alterações" if produto else "Cadastrar produto"):
            return
        if not all(campo.strip() for campo in (codigo, descricao, categoria)):
            st.error("Preencha o código interno, a descrição e a categoria.")
            return
        payload = {
            "codigo": codigo,
            "descricao": descricao,
            "categoria": categoria,
            "unidade": unidade,
            "tamanho": tamanho,
            "cor": cor,
        }
        try:
            if produto:
                service.atualizar_produto(produto["id"], {**payload, "ativo": ativo}, token)
                st.session_state.flash = "Produto atualizado."
            else:
                service.criar_produto(payload, token)
                st.session_state.flash = "Produto cadastrado."
        except APIError as error:
            report_error(error)
            return
        st.rerun()


def render_produtos(service, token, report_error):
    st.title("Produtos")
    try:
        produtos = service.produtos(token)
    except APIError as error:
        report_error(error)
        return

    with st.expander("Cadastrar produto"):
        formulario_produto(service, token, report_error)
    if not produtos:
        st.info("Nenhum produto cadastrado.")
        return

    por_id = {produto["id"]: produto for produto in produtos}

    def rotulo(produto_id):
        produto = por_id[produto_id]
        partes = [produto["codigo"], produto["descricao"], produto["tamanho"], produto["cor"]]
        if not produto["ativo"]:
            partes.append("Inativo")
        return " · ".join(filter(None, partes))

    ident = st.selectbox("Selecionar produto para editar", list(por_id), format_func=rotulo)
    formulario_produto(service, token, report_error, por_id[ident])
