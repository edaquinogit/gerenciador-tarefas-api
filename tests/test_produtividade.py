from datetime import datetime
from uuid import uuid4

from backend.api.produtividade import FUSO
from tests.test_admin_ui import app_with_api, labeled


def test_registro_individual_e_consulta_administrativa(client, setores):
    producao = setores["PRODUCAO"]
    admin = setores["ADMIN"]
    dados = {
        "produto": "Cobre-leito",
        "quantidade": 18,
        "unidade": "pecas",
        "request_id": str(uuid4()),
    }
    caminho = "/produtividade"
    assert client.post(caminho, headers=admin, json=dados).status_code == 403
    assert (
        client.post(caminho, headers=producao, json={**dados, "usuario_id": 1}).status_code == 422
    )
    criado = client.post(caminho, headers=producao, json=dados)
    assert criado.status_code == 201
    registro = criado.json()
    assert registro["quantidade"] == 18 and registro["setor"] == "PRODUCAO"
    assert client.post(caminho, headers=producao, json=dados).json() == registro
    assert (
        client.post(caminho, headers=producao, json={**dados, "quantidade": 19}).status_code == 409
    )
    parametros = {"dia": registro["dia"]}
    assert client.get(caminho, headers=producao, params=parametros).json() == [registro]
    for setor in ("SOLICITACAO", "COLETA_EMBALAGEM"):
        headers = setores[setor]
        assert client.get(caminho, headers=headers, params=parametros).status_code == 403
        assert client.post(caminho, headers=headers, json=dados).status_code == 403
        assert client.get(f"{caminho}/sinais", headers=headers).json()["apontamentos"] == 0
    assert client.get(caminho, headers=admin, params=parametros).json() == [registro]

    segundo = {
        "username": "segunda_operadora",
        "telefone": "79999990010",
        "password": "segredo-apenas-teste",
        "setor": "PRODUCAO",
    }
    assert client.post("/admin/funcionarios", headers=admin, json=segundo).status_code == 201
    login = client.post(
        "/token", data={"username": segundo["username"], "password": segundo["password"]}
    )
    assert login.status_code == 200
    segundo_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get(caminho, headers=segundo_headers, params=parametros).json() == []
    assert client.get(f"{caminho}/sinais", headers=admin).json()["apontamentos"] == registro["id"]


def test_funcionario_registra_e_administrador_confere_tela(monkeypatch, client, setores):
    def abrir(headers):
        app = app_with_api(monkeypatch, client)
        app.session_state.access_token = headers["Authorization"].removeprefix("Bearer ")
        app.run()
        labeled(app.radio, "Menu").set_value("Produtividade").run()
        return app

    funcionario = abrir(setores["PRODUCAO"])
    labeled(funcionario.text_input, "Produto ou atividade").set_value("Cobre-leito casal")
    labeled(funcionario.number_input, "Quantidade produzida").set_value(12)
    labeled(funcionario.button, "Registrar produção").click().run()
    assert not funcionario.exception and not funcionario.error
    assert labeled(funcionario.metric, "Total em peças").value == "12"
    admin = abrir(setores["ADMIN"])
    assert not admin.exception and not admin.error
    assert admin.dataframe[0].value.to_dict("records") == [
        {"Funcionário": "producao", "Unidade": "Peças", "Total": 12},
    ]
    data = datetime.now(FUSO).date().isoformat()
    assert len(client.get(f"/produtividade?dia={data}", headers=setores["ADMIN"]).json()) == 1


def test_menu_produtividade_oculto_para_outros_setores(monkeypatch, client, setores):
    for setor in ("SOLICITACAO", "COLETA_EMBALAGEM"):
        app = app_with_api(monkeypatch, client)
        app.session_state.access_token = setores[setor]["Authorization"].removeprefix("Bearer ")
        app.session_state["pagina_principal"] = "Produtividade"
        app.run()
        assert not app.exception
        menu = labeled(app.radio, "Menu")
        assert "Produtividade" not in menu.options
        assert menu.value == "Ordens de produção"
