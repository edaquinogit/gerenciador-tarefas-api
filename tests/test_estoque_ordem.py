from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.database.connection import build_engine
from backend.main import create_app
from tests.test_admin_ui import app_with_api, labeled
from tests.test_estoque import criar_produto, dados
from tests.test_materiais import cadastrar, dados_movimento
from tests.test_ordens import avancar, nova


def post(client, url, headers, payload, status=201):
    resultado = client.post(url, headers=headers, json=payload)
    assert resultado.status_code == status, resultado.text
    return resultado.json()


def expedir(produto_id, quantidade, **kwargs):
    return dados(
        "SAIDA", quantidade, produto_id=produto_id, destino="Loja Tobias Barreto", **kwargs
    )


def confirmar(produto_id, quantidade):
    return dados("ENTRADA", quantidade, produto_id=produto_id)


def iniciar_costura(client, ordem, producao):
    ordem = avancar(client, ordem, producao, "CORTANDO")
    return avancar(client, ordem, producao, "COSTURANDO")


def test_tecido_corte_conferencia_parcial_e_expedicao(client, setores):
    admin = setores["ADMIN"]
    producao = setores["PRODUCAO"]
    coleta = setores["COLETA_EMBALAGEM"]
    ordem = nova(client, admin, quantidade=100)
    rota = f"/ordens/{ordem['id']}"
    produto = criar_produto(client, admin)
    produto_id = int(produto.split("/")[-1])
    material, nova_posicao = cadastrar(client, admin)
    material_id = int(material.split("/")[-1])
    rolo = nova_posicao()
    retalho = nova_posicao("RT-01", "RETALHO")
    post(
        client,
        f"{material}/movimentacoes",
        admin,
        dados_movimento(rolo, "SALDO_INICIAL", quantidade="50"),
    )
    solicitacao = {
        "request_id": str(uuid4()),
        "material_id": material_id,
        "quantidade": "18.25",
        "motivo": "Corte do lote",
    }
    pedido = post(client, f"{rota}/materiais", producao, solicitacao)
    assert post(client, f"{rota}/materiais", producao, solicitacao)["id"] == pedido["id"]
    assert client.get(f"{material}/posicoes", headers=admin).json()[0]["saldo"] == "50"
    movimentos = f"{rota}/materiais/{pedido['id']}/movimentacoes"
    post(client, movimentos, producao, dados_movimento(rolo, "SAIDA", quantidade="18.25"), 403)
    post(client, movimentos, admin, dados_movimento(rolo, "SAIDA", quantidade="19"), 409)
    entrega = dados_movimento(rolo, "SAIDA", quantidade="18.25")
    saida = post(client, movimentos, admin, entrega)
    assert post(client, movimentos, admin, entrega) == saida
    assert saida["saldo_resultante"] == "31.75"
    post(
        client,
        f"{material}/movimentacoes",
        admin,
        dados_movimento(rolo, "DEVOLUCAO", quantidade="2.25", referencia_id=saida["id"]),
        409,
    )
    post(
        client,
        movimentos,
        admin,
        dados_movimento(retalho, "DEVOLUCAO", quantidade="2.25", referencia_id=saida["id"]),
    )
    resumo = client.get(f"{rota}/materiais", headers=producao).json()[0]
    assert (resumo["entregue"], resumo["devolvida"], resumo["consumo"]) == ("18.25", "2.25", "16")
    extrato = client.get(f"{rota}/materiais/movimentacoes", headers=admin).json()
    assert [(item["tipo"], item["posicao"], item["lote"]) for item in extrato] == [
        ("SAIDA", "R-01", "L1"),
        ("DEVOLUCAO", "RT-01", "L1"),
    ]

    acabados = f"{rota}/acabados"
    post(client, acabados, coleta, confirmar(produto_id, 60), 409)
    ordem = iniciar_costura(client, ordem, producao)
    post(client, acabados, coleta, expedir(produto_id, 1), 409)
    parte = confirmar(produto_id, 60)
    entrada = post(client, acabados, coleta, parte)
    assert post(client, acabados, coleta, parte) == entrada
    post(client, acabados, coleta, confirmar(produto_id, 41), 409)
    exp = post(client, acabados, coleta, expedir(produto_id, 25, referencia_pedido="PED-001"))
    assert exp["saldo_resultante"] == 35
    assert exp["referencia_pedido"] == "PED-001"
    post(client, acabados, coleta, expedir(produto_id, 36), 409)
    ordem = avancar(client, ordem, producao, "PRONTO")
    post(client, acabados, admin, confirmar(produto_id, 40))
    post(client, acabados, coleta, expedir(produto_id, 75))
    resumo = client.get(acabados, headers=admin).json()
    assert (resumo["confirmada"], resumo["expedida"]) == (100, 100)
    assert client.get(f"{produto}/saldo", headers=admin).json()["saldo"] == 0
    assert all(item["ordem_id"] == ordem["id"] for item in resumo["movimentos"])
    post(
        client,
        acabados,
        admin,
        dados("ESTORNO", None, produto_id=produto_id, estorna_id=entrada["id"]),
        409,
    )
    post(
        client,
        f"{produto}/movimentacoes",
        admin,
        dados("AJUSTE", 25, corrige_movimentacao_id=exp["id"]),
        409,
    )
    post(
        client, acabados, admin, dados("ESTORNO", None, produto_id=produto_id, estorna_id=exp["id"])
    )
    assert client.get(acabados, headers=admin).json()["expedida"] == 75
    assert client.get(f"{produto}/saldo", headers=admin).json()["saldo"] == 25


def test_privacidade_em_ordem_individual_e_extrato_acabado(client, setores):
    admin, producao, coleta = (
        setores[chave] for chave in ("ADMIN", "PRODUCAO", "COLETA_EMBALAGEM")
    )
    destinatario = client.get("/usuarios/me", headers=producao).json()["id"]
    ordem = nova(client, admin, destinatario_id=destinatario)
    ordem = iniciar_costura(client, ordem, producao)
    rota = f"/ordens/{ordem['id']}"
    produto = criar_produto(client, admin)
    produto_id = int(produto.split("/")[-1])
    post(client, f"{rota}/acabados", admin, confirmar(produto_id, 1))
    for recurso in ("materiais", "materiais/movimentacoes", "acabados"):
        assert client.get(f"{rota}/{recurso}", headers=coleta).status_code == 404
        assert client.get(f"{rota}/{recurso}", headers=producao).status_code == 200
    post(client, f"{rota}/acabados", coleta, confirmar(produto_id, 1), 404)
    assert client.get(f"{produto}/movimentacoes", headers=coleta).json() == []
    assert len(client.get(f"{produto}/movimentacoes", headers=admin).json()) == 1


def test_conferencias_concorrentes_respeitam_quantidade_da_ordem(tmp_path, client, setores):
    admin, producao, coleta = (
        setores[chave] for chave in ("ADMIN", "PRODUCAO", "COLETA_EMBALAGEM")
    )
    ordem = iniciar_costura(client, nova(client, admin, quantidade=100), producao)
    produto = criar_produto(client, admin)
    produto_id = int(produto.split("/")[-1])
    rota = f"/ordens/{ordem['id']}/acabados"
    engine = build_engine(f"sqlite:///{tmp_path / 'producao.db'}")
    with client.app.state.engine.connect() as origem, engine.connect() as destino:
        origem.connection.driver_connection.backup(destino.connection.driver_connection)
    try:
        with TestClient(create_app(client.app.state.settings, engine)) as compartilhado:
            barreira = Barrier(2)

            def conferir(dado):
                barreira.wait(timeout=5)
                return compartilhado.post(rota, json=dado, headers=coleta)

            with ThreadPoolExecutor(max_workers=2) as pool:
                respostas = list(
                    pool.map(conferir, [confirmar(produto_id, 60), confirmar(produto_id, 60)])
                )
            assert sorted(resposta.status_code for resposta in respostas) == [201, 409]
            assert compartilhado.get(rota, headers=coleta).json()["confirmada"] == 60
    finally:
        engine.dispose()


def test_interface_da_ordem_solicita_material_e_confere_pecas(monkeypatch, client, setores):
    admin = setores["ADMIN"]
    producao = setores["PRODUCAO"]
    ordem = iniciar_costura(client, nova(client, admin, quantidade=100), producao)
    cadastrar(client, admin)
    criar_produto(client, admin)
    app = app_with_api(monkeypatch, client)
    app.session_state.access_token = admin["Authorization"].removeprefix("Bearer ")
    app.run()
    labeled(app.radio, "Menu").set_value("Ordens de produção").run()
    app.session_state.ordem_detalhe = ordem["id"]
    app.run()
    labeled(app.checkbox, "Materiais, conferência e expedição").check().run()
    labeled(app.text_input, "Quantidade solicitada").set_value("3,5")
    labeled(app.text_input, "Motivo da solicitação").set_value(" tecido para produção")
    labeled(app.button, "Solicitar material").click().run()
    assert (
        client.get(f"/ordens/{ordem['id']}/materiais", headers=admin).json()[0]["solicitada"]
        == "3.5"
    )
    labeled(app.number_input, "Quantidade de peças ou kits").set_value(60)
    labeled(app.text_input, "Motivo da movimentação de produto acabado").set_value(
        "Primeira conferência"
    )
    labeled(app.button, "Conferir peças prontas").click().run()
    assert not app.exception and not app.error
    assert labeled(app.metric, "Conferidos").value == "60 de 100 peças"
