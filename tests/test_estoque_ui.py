import requests

from tests.test_admin_ui import app_with_api, labeled
from tests.test_estoque import criar_produto


def abrir_estoque(monkeypatch, client, headers):
    app = app_with_api(monkeypatch, client)
    app.session_state.access_token = headers["Authorization"].removeprefix("Bearer ")
    app.run()
    labeled(app.radio, "Menu").set_value("Estoque").run()
    return app


def test_admin_e_coleta_movimentam_e_conferem_extrato(monkeypatch, client, setores):
    produto = criar_produto(client, setores["ADMIN"])
    admin = abrir_estoque(monkeypatch, client, setores["ADMIN"])
    labeled(admin.text_input, "Buscar por código ou descrição").set_value("cl-01").run()
    labeled(admin.selectbox, "Categoria").select("Cama").run()
    labeled(admin.number_input, "Quantidade").set_value(10)
    labeled(admin.text_input, "Motivo").set_value("Contagem inicial")
    labeled(admin.button, "Registrar movimentação").click().run()
    assert not admin.exception and not admin.error
    assert labeled(admin.metric, "Saldo atual").value == "10 peças"

    coleta = abrir_estoque(monkeypatch, client, setores["COLETA_EMBALAGEM"])
    tipo = labeled(coleta.selectbox, "Tipo de movimentação")
    assert tipo.options == ["Entrada", "Saída por expedição"]
    tipo.select("SAIDA").run()
    labeled(coleta.number_input, "Quantidade").set_value(11)
    labeled(coleta.text_input, "Motivo").set_value("Pedido expedido")
    labeled(coleta.button, "Registrar movimentação").click().run()
    assert any("Saldo insuficiente" in erro.value for erro in coleta.error)
    labeled(coleta.number_input, "Quantidade").set_value(7)
    labeled(coleta.button, "Registrar movimentação").click().run()
    assert not coleta.exception and not coleta.error
    assert labeled(coleta.metric, "Saldo atual").value == "3 peças"

    extrato = client.get(f"{produto}/movimentacoes", headers=setores["ADMIN"]).json()
    assert [movimento["tipo"] for movimento in extrato] == ["SAIDA", "SALDO_INICIAL"]
    assert coleta.dataframe[1].value["Variação"].tolist() == ["-7", "+10"]


def test_reenvio_aproveita_movimento_quando_resposta_se_perde(monkeypatch, client, admin_headers):
    produto = criar_produto(client, admin_headers)
    app = abrir_estoque(monkeypatch, client, admin_headers)
    request = requests.request
    reenvios = []

    def perder_primeira_resposta(method, url, **kwargs):
        resposta = request(method, url, **kwargs)
        if method == "POST" and url.endswith(f"{produto}/movimentacoes"):
            reenvios.append(kwargs["json"]["request_id"])
            if len(reenvios) == 1:
                raise requests.Timeout()
        return resposta

    monkeypatch.setattr(requests, "request", perder_primeira_resposta)
    labeled(app.number_input, "Quantidade").set_value(10)
    labeled(app.text_input, "Motivo").set_value("Contagem inicial")
    labeled(app.button, "Registrar movimentação").click().run()
    labeled(app.button, "Reenviar movimentação").click().run()
    assert not app.exception and not app.error
    assert len(reenvios) == 2 and reenvios[0] == reenvios[1]
    assert labeled(app.metric, "Saldo atual").value == "10 peças"
    assert len(client.get(f"{produto}/movimentacoes", headers=admin_headers).json()) == 1
