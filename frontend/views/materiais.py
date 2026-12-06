from base64 import b64decode, b64encode
from decimal import Decimal, InvalidOperation
from uuid import uuid4

import streamlit as st

from backend.schemas.material import MAX_PDF_BYTES
from frontend.services.task_service import APIError
from frontend.views.ordens import horario

CATEGORIAS = {"TECIDO": "Tecido", "AVIAMENTO": "Aviamento", "EMBALAGEM": "Embalagem"}
POSICOES = {"ROLO": "Rolo", "RETALHO": "Retalho", "GERAL": "Posição geral"}
TIPOS = {
    "SALDO_INICIAL": "Saldo inicial",
    "ENTRADA": "Entrada por compra",
    "SAIDA": "Saída para corte",
    "DEVOLUCAO": "Devolução do corte",
    "PERDA": "Perda",
    "AJUSTE": "Ajuste por contagem",
    "ESTORNO": "Estorno",
}
LIMITE_EXTRATO = 20


def formatar_quantidade(valor):
    return format(Decimal(valor), "f").replace(".", ",")


def cadastrar_material(service, token, report_error):
    with st.expander("Cadastrar material"):
        categoria = st.selectbox(
            "Categoria do material", list(CATEGORIAS), format_func=CATEGORIAS.get
        )
        tecido = categoria == "TECIDO"
        with st.form(f"cadastro_material_{categoria}", clear_on_submit=True):
            codigo = st.text_input("Código do material", max_chars=64)
            descricao = st.text_input("Descrição do material", max_chars=150)
            unidade = st.selectbox(
                "Unidade de estoque", ["m", "kg"] if tecido else ["un", "m", "kg"]
            )
            tipo_tecido = st.text_input("Tipo de tecido", max_chars=80) if tecido else ""
            cor = st.text_input("Cor do material", max_chars=80)
            largura = (
                st.number_input("Largura (mm)", min_value=1, max_value=100_000, value=None)
                if tecido
                else None
            )
            if not st.form_submit_button("Salvar material"):
                return
        if (
            not codigo.strip()
            or not descricao.strip()
            or (tecido and (not tipo_tecido.strip() or not cor.strip() or largura is None))
        ):
            st.error("Preencha o código, a descrição e os campos obrigatórios do tecido.")
            return
        try:
            service.criar_material(
                {
                    "codigo": codigo,
                    "descricao": descricao,
                    "categoria": categoria,
                    "unidade": unidade,
                    "tipo_tecido": tipo_tecido,
                    "cor": cor,
                    "largura_mm": largura,
                },
                token,
            )
        except APIError as error:
            report_error(error)
            return
        st.session_state.flash = "Material cadastrado."
        st.rerun()


def cadastrar_posicao(service, token, material, report_error):
    tipos = ["ROLO", "RETALHO"] if material["categoria"] == "TECIDO" else ["GERAL"]
    with st.expander("Cadastrar rolo, retalho ou posição"):
        with st.form(f"cadastro_posicao_{material['id']}", clear_on_submit=True):
            tipo = st.selectbox("Tipo de posição", tipos, format_func=POSICOES.get)
            codigo = st.text_input("Identificação da posição", max_chars=64)
            local = st.text_input("Localização", max_chars=120)
            lote = st.text_input("Lote (opcional)", max_chars=80)
            if not st.form_submit_button("Salvar posição"):
                return
        if not codigo.strip() or not local.strip():
            st.error("Informe a identificação e a localização.")
            return
        try:
            service.criar_posicao_material(
                material["id"],
                {"tipo": tipo, "codigo": codigo, "localizacao": local, "lote": lote},
                token,
            )
        except APIError as error:
            report_error(error)
            return
        st.session_state.flash = "Posição cadastrada."
        st.rerun()


def enviar(service, token, material_id, payload, chave, chave_extrato, report_error):
    try:
        movimento = service.movimentar_material(material_id, payload, token)
    except APIError as error:
        if error.status_code in {400, 403, 404, 409, 422}:
            st.session_state.pop(f"{chave}_pendente", None)
            if payload["tipo"] == "AJUSTE":
                st.session_state.pop(f"{chave}_saldo_conferido", None)
        report_error(error)
        return
    st.session_state.pop(f"{chave}_pendente", None)
    st.session_state.pop(f"{chave}_saldo_conferido", None)
    st.session_state[f"{chave}_form"] = st.session_state.get(f"{chave}_form", 0) + 1
    st.session_state[f"{chave_extrato}_paginas"] = [None]
    saldo = formatar_quantidade(movimento["saldo_resultante"])
    st.session_state.flash = f"Movimentação registrada. Saldo na posição: {saldo}."
    st.rerun()


def formulario_movimento(service, token, material, posicao, chave_extrato, report_error):
    chave = f"{chave_extrato}_{posicao['id']}"
    st.subheader("Movimentar material")
    if pendente := st.session_state.get(f"{chave}_pendente"):
        st.warning(f"Confirmação pendente de {TIPOS[pendente['tipo']].lower()}.")
        if st.button("Reenviar lançamento"):
            enviar(service, token, material["id"], pendente, chave, chave_extrato, report_error)
        return

    tipos = list(TIPOS)
    if posicao["iniciado"]:
        tipos.remove("SALDO_INICIAL")
    nome_form = f"{chave}_form_{st.session_state.get(f'{chave}_form', 0)}"
    tipo = st.selectbox("Tipo de lançamento", tipos, format_func=TIPOS.get, key=f"{nome_form}_tipo")
    entrada = tipo == "ENTRADA"
    ajuste = tipo == "AJUSTE"
    saldo_conferido = None
    if ajuste:
        saldo_conferido = st.session_state.setdefault(f"{chave}_saldo_conferido", posicao["saldo"])
    else:
        st.session_state.pop(f"{chave}_saldo_conferido", None)
    with st.form(f"{nome_form}_{tipo}"):
        if ajuste:
            st.caption(f"Saldo conferido no sistema: {formatar_quantidade(saldo_conferido)}.")
        quantidade = ""
        if tipo != "ESTORNO":
            rotulo = "Quantidade contada" if ajuste else "Quantidade do material"
            quantidade = st.text_input(f"{rotulo} ({material['unidade']})", max_chars=20)
        motivo = st.text_input("Motivo do lançamento", max_chars=500)
        destino = (
            st.text_input("Destino da saída", value="Corte", max_chars=120)
            if tipo == "SAIDA"
            else ""
        )
        fornecedor = st.text_input("Fornecedor", max_chars=150) if entrada else ""
        nota = (
            st.text_input("Referência da nota fiscal (opcional)", max_chars=80) if entrada else ""
        )
        pdf = (
            st.file_uploader("PDF da nota (opcional, até 2 MB)", type=["pdf"]) if entrada else None
        )
        referencia = None
        if tipo in {"DEVOLUCAO", "ESTORNO"}:
            rotulo = (
                "Nº da saída devolvida" if tipo == "DEVOLUCAO" else "Nº do lançamento a estornar"
            )
            referencia = st.number_input(rotulo, min_value=1, value=None, step=1)
        if not st.form_submit_button("Registrar lançamento"):
            return

    try:
        valor = Decimal(quantidade.strip().replace(",", ".")) if tipo != "ESTORNO" else None
    except InvalidOperation:
        st.error("Informe a quantidade em números.")
        return
    if valor is not None and (
        not valor.is_finite()
        or valor < 0
        or valor > Decimal("2147483.647")
        or (valor == 0 and tipo not in {"SALDO_INICIAL", "AJUSTE"})
        or valor
        != valor.quantize(Decimal("1") if material["unidade"] == "un" else Decimal("0.001"))
    ):
        st.error(
            "Informe um valor válido com até três casas decimais, ou um inteiro para unidades."
        )
        return
    if (
        not motivo.strip()
        or (entrada and not fornecedor.strip())
        or (tipo == "SAIDA" and not destino.strip())
        or (tipo in {"DEVOLUCAO", "ESTORNO"} and referencia is None)
        or (pdf is not None and (pdf.size > MAX_PDF_BYTES or not nota.strip()))
    ):
        st.error(
            "Confira os campos obrigatórios. Para anexar um PDF, informe a referência da nota."
        )
        return
    payload = {
        "request_id": str(uuid4()),
        "posicao_id": posicao["id"],
        "tipo": tipo,
        "quantidade": str(valor) if valor is not None else None,
        "saldo_conferido": saldo_conferido,
        "motivo": motivo,
        "destino": destino,
        "fornecedor": fornecedor,
        "nota_fiscal": nota,
        "pdf_base64": b64encode(pdf.getvalue()).decode("ascii") if pdf is not None else None,
        "referencia_id": referencia,
    }
    st.session_state[f"{chave}_pendente"] = payload
    enviar(service, token, material["id"], payload, chave, chave_extrato, report_error)


def render_extrato(service, token, material_id, posicoes, chave, report_error):
    st.subheader("Histórico de movimentações do material")
    chave_paginas = f"{chave}_paginas"
    paginas = st.session_state.get(chave_paginas, [None])
    params = {"limite": LIMITE_EXTRATO + 1}
    if paginas[-1] is not None:
        params["antes_de"] = paginas[-1]
    movimentos = service.extrato_material(material_id, token, **params)
    if not movimentos:
        st.info("Ainda não há movimentações para este material.")
        return
    linhas = movimentos[:LIMITE_EXTRATO]
    st.dataframe(
        [
            {
                "Nº": mov["id"],
                "Data": horario(mov["criado_em"]),
                "Tipo": TIPOS[mov["tipo"]],
                "Posição": posicoes.get(mov["posicao_id"], {}).get("codigo", mov["posicao_id"]),
                "Variação": formatar_quantidade(mov["variacao"]),
                "Saldo da posição": formatar_quantidade(mov["saldo_resultante"]),
                "Responsável": mov["usuario_nome"],
                "Motivo": mov["motivo"],
                "Fornecedor": mov["fornecedor"],
                "Nota fiscal": mov["nota_fiscal"],
                "Destino": mov["destino"],
                "Saída de origem": mov["origem_id"],
                "Estorno de": mov["estorno_de"],
            }
            for mov in linhas
        ],
        hide_index=True,
    )
    anterior, seguinte = st.columns(2)
    if anterior.button("Mais recentes", key=f"{chave}_recentes", disabled=len(paginas) == 1):
        st.session_state[chave_paginas] = paginas[:-1]
        st.rerun()
    if seguinte.button(
        "Mais antigas", key=f"{chave}_antigas", disabled=len(movimentos) <= LIMITE_EXTRATO
    ):
        st.session_state[chave_paginas] = [*paginas, linhas[-1]["id"]]
        st.rerun()
    notas = {mov["id"]: mov["nota_fiscal"] for mov in linhas if mov["tem_anexo"]}
    if notas:
        ident = st.selectbox(
            "Nota com PDF",
            [None, *notas],
            format_func=lambda item: f"{notas[item]} · movimento {item}" if item else "Selecione",
        )
        if ident is not None and st.button("Preparar PDF"):
            try:
                anexo = service.nota_material(material_id, ident, token)
            except APIError as error:
                report_error(error)
            else:
                st.download_button(
                    "Baixar PDF",
                    b64decode(anexo["pdf_base64"]),
                    file_name=f"nota-movimento-{ident}.pdf",
                    mime="application/pdf",
                    on_click="ignore",
                )


def render_materiais(service, token, user, report_error):
    st.title("Estoque de materiais")
    cadastrar_material(service, token, report_error)
    try:
        materiais = service.materiais(token)
        termo = st.text_input("Buscar material por código, descrição ou cor").strip().casefold()
        filtrados = {
            item["id"]: item
            for item in materiais
            if termo in f"{item['codigo']} {item['descricao']} {item['cor']}".casefold()
        }
        if not filtrados:
            st.info("Nenhum material encontrado.")
            return
        material_id = st.selectbox(
            "Material",
            list(filtrados),
            format_func=lambda ident: f"{filtrados[ident]['codigo']} · {filtrados[ident]['descricao']}",
        )
        material = filtrados[material_id]
        if material["categoria"] == "TECIDO":
            st.caption(
                f"{material['tipo_tecido']} · {material['cor']} · {material['largura_mm']} mm"
            )
        cadastrar_posicao(service, token, material, report_error)
        posicoes = {item["id"]: item for item in service.posicoes_material(material_id, token)}
        if not posicoes:
            st.info("Cadastre uma posição para registrar o primeiro saldo.")
            return
        total = sum(Decimal(item["saldo"]) for item in posicoes.values())
        st.metric("Saldo total do material", f"{formatar_quantidade(total)} {material['unidade']}")
        st.dataframe(
            [
                {
                    "Posição": item["codigo"],
                    "Tipo": POSICOES[item["tipo"]],
                    "Lote": item["lote"],
                    "Localização": item["localizacao"],
                    "Saldo": formatar_quantidade(item["saldo"]),
                }
                for item in posicoes.values()
            ],
            hide_index=True,
        )
        selecionada = st.selectbox(
            "Posição para movimentar",
            list(posicoes),
            format_func=lambda ident: posicoes[ident]["codigo"],
        )
        chave = f"materiais_{user['id']}_{material_id}"
        formulario_movimento(service, token, material, posicoes[selecionada], chave, report_error)
        render_extrato(service, token, material_id, posicoes, chave, report_error)
    except APIError as error:
        report_error(error)
