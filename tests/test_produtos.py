from tests.test_admin_ui import app_with_api, labeled


def test_admin_cadastra_edita_e_desativa_variacoes(client, admin_headers):
    url = "/admin/produtos"
    casal = {
        "codigo": " cl-casal-az ",
        "descricao": "Cobre-leito",
        "categoria": "Cama",
        "unidade": "pecas",
        "tamanho": "Casal",
        "cor": "Azul",
    }
    queen = {**casal, "codigo": "CL-QUEEN-AZ", "tamanho": "Queen"}

    def criar(dados):
        return client.post(url, json=dados, headers=admin_headers)

    criado = criar(casal)
    assert criado.status_code == 201
    assert criado.json()["codigo"] == "CL-CASAL-AZ"
    segundo = criar(queen)
    assert segundo.status_code == 201
    assert criado.json()["id"] != segundo.json()["id"]
    assert criar({**casal, "codigo": "CL-CASAL-AZ"}).status_code == 409
    assert criar({**casal, "codigo": "   "}).status_code == 422
    assert criar({**casal, "unidade": "metros"}).status_code == 422

    caminho = f"{url}/{criado.json()['id']}"
    conflito = client.put(caminho, json={**queen, "ativo": False}, headers=admin_headers)
    assert conflito.status_code == 409
    alterado = client.put(
        caminho,
        json={**casal, "descricao": "Cobre-leito casal", "ativo": False},
        headers=admin_headers,
    )
    assert alterado.status_code == 200
    assert alterado.json()["ativo"] is False
    assert alterado.json()["descricao"] == "Cobre-leito casal"
    assert client.get(url, headers=admin_headers).json() == [alterado.json(), segundo.json()]


def test_catalogo_exige_administrador(client, user_factory):
    url = "/admin/produtos"
    assert client.get(url).status_code == 401
    headers = user_factory()
    assert client.get(url, headers=headers).status_code == 403
    assert client.post(url, json={}, headers=headers).status_code == 403
    assert client.put(f"{url}/1", json={}, headers=headers).status_code == 403


def test_menu_produtos_cadastra_e_desativa(monkeypatch, client, admin_headers):
    app = app_with_api(monkeypatch, client)
    app.session_state.access_token = admin_headers["Authorization"].removeprefix("Bearer ")
    app.run()
    labeled(app.radio, "Menu").set_value("Produtos").run()
    labeled(app.text_input, "Código interno").set_value("cl-01")
    labeled(app.text_input, "Descrição").set_value("Cobre-leito")
    labeled(app.text_input, "Categoria").set_value("Cama")
    labeled(app.text_input, "Tamanho").set_value("Casal")
    labeled(app.button, "Cadastrar produto").click().run()
    assert not app.exception and not app.error
    labeled(app.checkbox, "Produto ativo").uncheck()
    labeled(app.button, "Salvar alterações").click().run()
    assert not app.exception and not app.error
    (produto,) = client.get("/admin/produtos", headers=admin_headers).json()
    assert produto["codigo"] == "CL-01"
    assert produto["tamanho"] == "Casal"
    assert produto["ativo"] is False
