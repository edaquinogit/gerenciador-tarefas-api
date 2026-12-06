from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlmodel import SQLModel

from backend.core.config import Settings
from backend.database.connection import build_engine
from backend.main import create_app
from tests.test_estoque_ui import abrir_estoque, labeled

MATERIAIS = "/estoque/materiais"


def cadastrar(client, headers, codigo="TEC-01"):
    resposta = client.post(
        MATERIAIS,
        headers=headers,
        json={
            "codigo": codigo,
            "descricao": "Voil liso",
            "categoria": "TECIDO",
            "unidade": "m",
            "tipo_tecido": "Voil",
            "cor": "Branco",
            "largura_mm": 2800,
        },
    )
    assert resposta.status_code == 201, resposta.text
    material = f"{MATERIAIS}/{resposta.json()['id']}"

    def nova_posicao(codigo="R-01", tipo="ROLO"):
        resposta = client.post(
            f"{material}/posicoes",
            headers=headers,
            json={"codigo": codigo, "tipo": tipo, "localizacao": "Prateleira A", "lote": "L1"},
        )
        assert resposta.status_code == 201, resposta.text
        return resposta.json()["id"]

    return material, nova_posicao


def dados_movimento(posicao, tipo, **dados):
    return {
        "request_id": str(uuid4()),
        "posicao_id": posicao,
        "tipo": tipo,
        "motivo": "Teste de estoque",
        **dados,
    }


def test_ciclo_fracionado_nota_e_reenvio(client, setores):
    admin = setores["ADMIN"]
    material, nova_posicao = cadastrar(client, admin)
    rolo = nova_posicao()
    retalho = nova_posicao("RT-01", "RETALHO")
    url = f"{material}/movimentacoes"

    def movimentar(tipo, **dados):
        return client.post(url, headers=admin, json=dados_movimento(rolo, tipo, **dados))

    pdf = b64encode(b"%PDF-1.4\nTeste").decode()
    entrada = dados_movimento(
        rolo,
        "ENTRADA",
        quantidade="50",
        fornecedor="Fornecedor A",
        nota_fiscal="123",
        pdf_base64=pdf,
    )
    primeira = client.post(url, headers=admin, json=entrada)
    assert primeira.status_code == 201, primeira.text
    entrada_id = primeira.json()["id"]
    assert (
        client.post(url, headers=admin, json={**entrada, "quantidade": "50.000"}).json()
        == primeira.json()
    )
    assert client.post(url, headers=admin, json={**entrada, "quantidade": "51"}).status_code == 409
    anexo_url = f"{url}/{entrada_id}/nota"
    assert client.get(anexo_url, headers=admin).json() == {"pdf_base64": pdf}
    assert client.get(anexo_url, headers=setores["COLETA_EMBALAGEM"]).status_code == 403
    assert client.get(MATERIAIS, headers=setores["PRODUCAO"]).status_code == 403
    assert movimentar("SALDO_INICIAL", quantidade="1").status_code == 409
    assert movimentar("SAIDA", quantidade="50.001", destino="Corte").status_code == 409

    saida = movimentar("SAIDA", quantidade="18.250", destino="Corte")
    assert saida.status_code == 201, saida.text
    assert saida.json()["saldo_resultante"] == "31.75"
    saida_id = saida.json()["id"]
    assert movimentar("DEVOLUCAO", quantidade="2.250", referencia_id=saida_id).status_code == 201
    payload = dados_movimento(retalho, "DEVOLUCAO", quantidade="0.4", referencia_id=saida_id)
    devolucao = client.post(url, headers=admin, json=payload)
    assert devolucao.status_code == 201, devolucao.text
    assert movimentar("DEVOLUCAO", quantidade="16", referencia_id=saida_id).status_code == 409
    assert movimentar("ESTORNO", referencia_id=saida_id).status_code == 409

    posicoes = client.get(f"{material}/posicoes", headers=admin).json()
    assert {item["codigo"]: item["saldo"] for item in posicoes} == {"R-01": "34", "RT-01": "0.4"}
    extrato = client.get(url, headers=admin).json()
    assert [mov["tipo"] for mov in extrato] == ["DEVOLUCAO", "DEVOLUCAO", "SAIDA", "ENTRADA"]
    assert extrato[-1]["tem_anexo"] is True
    estorno = dados_movimento(retalho, "ESTORNO", referencia_id=devolucao.json()["id"])
    assert client.post(url, headers=admin, json=estorno).status_code == 201
    assert (
        client.post(url, headers=admin, json={**estorno, "request_id": str(uuid4())}).status_code
        == 409
    )


def test_saldo_inicial_ajuste_contagem_e_perda(client, admin_headers):
    material, nova_posicao = cadastrar(client, admin_headers)
    posicao = nova_posicao()

    def movimentar(tipo, **dados):
        return client.post(
            f"{material}/movimentacoes",
            headers=admin_headers,
            json=dados_movimento(posicao, tipo, **dados),
        )

    assert movimentar("SALDO_INICIAL", quantidade="10.125").status_code == 201
    perda = movimentar("PERDA", quantidade="0.125")
    assert perda.json()["saldo_resultante"] == "10"
    assert movimentar("AJUSTE", quantidade="8.25", saldo_conferido="10.125").status_code == 409
    ajuste = movimentar("AJUSTE", quantidade="8.25", saldo_conferido="10")
    assert ajuste.json()["variacao"] == "-1.75"
    estorno = movimentar("ESTORNO", referencia_id=ajuste.json()["id"])
    assert estorno.json()["saldo_resultante"] == "10"


def test_saidas_concorrentes_de_um_rolo(tmp_path):
    from sqlmodel import Session

    from backend.schemas.usuario import UsuarioCreate
    from backend.services.usuarios import criar_primeiro_admin

    engine = build_engine(f"sqlite:///{tmp_path / 'estoque.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        criar_primeiro_admin(
            session,
            UsuarioCreate(username="admin", telefone="79999990001", password="senha-admin-123"),
        )
    settings = Settings(_env_file=None, SECRET_KEY="chave-teste-concorrente-com-32-caracteres")
    with TestClient(create_app(settings, engine)) as client:
        auth = client.post("/token", data={"username": "admin", "password": "senha-admin-123"})
        admin = {"Authorization": f"Bearer {auth.json()['access_token']}"}
        material, nova_posicao = cadastrar(client, admin)
        rolo = nova_posicao()
        url = f"{material}/movimentacoes"
        assert (
            client.post(
                url, headers=admin, json=dados_movimento(rolo, "SALDO_INICIAL", quantidade="10")
            ).status_code
            == 201
        )

        def baixar(_):
            return client.post(
                url,
                headers=admin,
                json=dados_movimento(rolo, "SAIDA", quantidade="8", destino="Corte"),
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(baixar, range(2))) == [201, 409]
        assert client.get(f"{material}/posicoes", headers=admin).json()[0]["saldo"] == "2"
    engine.dispose()


def test_interface_cadastra_tecido_rolo_e_saldo(monkeypatch, client, admin_headers):
    app = abrir_estoque(monkeypatch, client, admin_headers)
    labeled(app.radio, "Área do estoque").set_value("Materiais").run()
    labeled(app.text_input, "Código do material").set_value("F-01")
    labeled(app.text_input, "Descrição do material").set_value("Tricoline branca")
    labeled(app.text_input, "Tipo de tecido").set_value("Tricoline")
    labeled(app.text_input, "Cor do material").set_value("Branca")
    labeled(app.number_input, "Largura (mm)").set_value(1500)
    labeled(app.button, "Salvar material").click().run()
    labeled(app.text_input, "Identificação da posição").set_value("ROLO-1")
    labeled(app.text_input, "Localização").set_value("Prateleira A")
    labeled(app.button, "Salvar posição").click().run()
    labeled(app.text_input, "Quantidade do material (m)").set_value("12,5")
    labeled(app.text_input, "Motivo do lançamento").set_value("Contagem física")
    labeled(app.button, "Registrar lançamento").click().run()
    assert not app.exception and not app.error
    assert labeled(app.metric, "Saldo total do material").value == "12,5 m"
