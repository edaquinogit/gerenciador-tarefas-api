from datetime import date, timedelta

from tests.test_admin_ui import app_with_api, labeled
from tests.test_ordens import avancar, comando, nova, payload


def login_funcionario(client, admin, nome, setor):
    cadastro = client.post(
        "/admin/funcionarios",
        headers=admin,
        json={
            "username": nome,
            "telefone": "79999990010",
            "password": "senha-exclusiva-de-teste",
            "setor": setor,
        },
    )
    assert cadastro.status_code == 201
    login = client.post("/token", data={"username": nome, "password": "senha-exclusiva-de-teste"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_ordens_individuais_isoladas_na_fila_historico_acoes_e_avisos(client, setores):
    admin = setores["ADMIN"]
    producao = setores["PRODUCAO"]
    colega = login_funcionario(client, admin, "segunda_costureira", "PRODUCAO")
    destinatario = client.get("/usuarios/me", headers=producao).json()["id"]
    global_ = nova(client, admin)
    sinais = client.get("/produtividade/sinais", headers=colega).json()
    dados = payload(produto="Lote individual", destinatario_id=destinatario)
    assert client.post("/ordens", headers=setores["SOLICITACAO"], json=dados).status_code == 403
    enviada = client.post("/ordens", headers=admin, json=dados)
    assert enviada.status_code == 201
    ordem = enviada.json()
    assert ordem["destinatario_nome"] == "producao"
    assert client.post("/ordens", headers=admin, json=dados).json() == ordem

    for headers in (colega, setores["SOLICITACAO"], setores["COLETA_EMBALAGEM"]):
        pagina = client.get("/ordens/pagina", headers=headers).json()
        assert pagina["total"] == 1
        assert pagina["itens"][0]["id"] == global_["id"]
        assert client.get("/ordens?visibilidade=individuais", headers=headers).json() == []
        assert client.get(f"/ordens/{ordem['id']}", headers=headers).status_code == 404
        assert client.get(f"/ordens/{ordem['id']}/historico", headers=headers).status_code == 404

    assert client.get("/produtividade/sinais", headers=colega).json() == sinais
    assert client.get("/produtividade/sinais", headers=producao).json()["ordens"] > sinais["ordens"]
    for headers in (admin, producao):
        pagina = client.get("/ordens/pagina?visibilidade=individuais", headers=headers).json()
        assert pagina["total"] == 1
        assert pagina["itens"][0]["id"] == ordem["id"]

    caminho = f"/ordens/{ordem['id']}"
    assert (
        client.patch(
            caminho + "/etapa", headers=colega, json=comando(1, status="CORTANDO")
        ).status_code
        == 404
    )
    for status in ("CORTANDO", "COSTURANDO", "PRONTO"):
        ordem = avancar(client, ordem, producao, status)
    for headers in (admin, producao):
        avisos = client.get("/notificacoes", headers=headers).json()["itens"]
        assert [aviso["ordem_id"] for aviso in avisos] == [ordem["id"]]
    assert client.get("/notificacoes", headers=colega).json()["total"] == 0


def test_admin_seleciona_destinatario_pela_tela(monkeypatch, client, setores):
    admin = setores["ADMIN"]
    app = app_with_api(monkeypatch, client)
    app.session_state.access_token = admin["Authorization"].removeprefix("Bearer ")
    app.run()
    labeled(app.radio, "Menu").set_value("Ordens de produção").run()
    campo = labeled(app.selectbox, "Destinatário da ordem")
    assert campo.options[0].startswith("Global")
    id_producao = client.get("/usuarios/me", headers=setores["PRODUCAO"]).json()["id"]
    campo.select(id_producao).run()
    labeled(app.text_input, "Produto").set_value("Capa individual")
    labeled(app.text_input, "Especificação (medida, cor ou tecido)").set_value("Casal")
    labeled(app.date_input, "Data limite").set_value(date.today() + timedelta(days=1))
    labeled(app.button, "Enviar para produção").click().run()
    assert not app.exception and not app.error
    ordem = client.get("/ordens?visibilidade=individuais", headers=admin).json()[0]
    assert ordem["destinatario_id"] == id_producao
    assert labeled(app.selectbox, "Destinatário da ordem").value == 0


def test_destinatario_deve_ser_funcionario_ativo(client, setores):
    admin = setores["ADMIN"]
    admin_id = client.get("/usuarios/me", headers=admin).json()["id"]
    for ident in (admin_id, 99999):
        assert (
            client.post("/ordens", headers=admin, json=payload(destinatario_id=ident)).status_code
            == 422
        )
