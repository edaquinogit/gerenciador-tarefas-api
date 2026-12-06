from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.database.connection import build_engine
from backend.main import create_app
from tests.test_migrations import run


def criar_produto(client, headers):
    resposta = client.post(
        "/admin/produtos",
        headers=headers,
        json={
            "codigo": "CL-01",
            "descricao": "Cobre-leito",
            "categoria": "Cama",
            "unidade": "pecas",
        },
    )
    assert resposta.status_code == 201
    return f"/estoque/produtos/{resposta.json()['id']}"


def dados(tipo, quantidade, **extras):
    return {
        "tipo": tipo,
        "quantidade": quantidade,
        "motivo": "Conferência de estoque",
        "request_id": str(uuid4()),
        **extras,
    }


def test_estoque_registra_historico_e_respeita_permissoes(client, setores):
    admin = setores["ADMIN"]
    operador = setores["COLETA_EMBALAGEM"]
    produto = criar_produto(client, admin)
    url = f"{produto}/movimentacoes"

    def registrar(payload, headers=admin):
        return client.post(url, headers=headers, json=payload)

    assert client.get(f"{produto}/saldo", headers=operador).json()["saldo"] == 0
    assert client.get("/estoque/produtos", headers=operador).json()[0]["saldo"] == 0
    assert client.get(url, headers=setores["PRODUCAO"]).status_code == 403
    assert registrar(dados("ENTRADA", 10), setores["PRODUCAO"]).status_code == 403
    assert registrar(dados("SALDO_INICIAL", 0)).status_code == 201
    assert registrar(dados("SALDO_INICIAL", 10)).status_code == 409
    assert registrar(dados("AJUSTE", 1), operador).status_code == 403
    assert registrar(dados("ENTRADA", 10), operador).json()["saldo_resultante"] == 10
    assert registrar(dados("PERDA", 1)).json()["saldo_resultante"] == 9

    saida = registrar(dados("SAIDA", 7), operador)
    assert saida.status_code == 201
    assert saida.json()["saldo_resultante"] == 2
    assert saida.json()["usuario_nome"] == "coleta_embalagem"
    assert registrar(dados("SAIDA", 3), operador).status_code == 409
    correcao = dados("AJUSTE", 7, corrige_movimentacao_id=saida.json()["id"])
    corrigido = registrar(correcao)
    assert corrigido.status_code == 201
    assert corrigido.json()["saldo_resultante"] == 9
    assert registrar(correcao).json() == corrigido.json()
    assert registrar({**correcao, "request_id": str(uuid4())}).status_code == 409
    assert registrar({**correcao, "quantidade": 10}).status_code == 409

    extrato = client.get(url, headers=admin).json()
    assert [movimento["variacao"] for movimento in extrato] == [7, -7, -1, 10, 0]
    assert client.get(f"{produto}/saldo", headers=admin).json()["saldo"] == 9
    pagina = client.get(url, headers=admin, params={"limite": 1, "antes_de": extrato[0]["id"]})
    assert pagina.json() == [extrato[1]]


def test_duas_baixas_simultaneas_e_reenvio(tmp_path, admin_headers, client):
    # Usa conexões distintas a um banco em disco, como a aplicação em execução.
    engine = build_engine(f"sqlite:///{tmp_path / 'estoque.db'}")
    with client.app.state.engine.connect() as origem, engine.connect() as destino:
        origem.connection.driver_connection.backup(destino.connection.driver_connection)
    settings = client.app.state.settings
    try:
        with TestClient(create_app(settings, engine)) as api:
            produto = criar_produto(api, admin_headers)
            url = f"{produto}/movimentacoes"
            inicial = api.post(url, headers=admin_headers, json=dados("SALDO_INICIAL", 10))
            assert inicial.status_code == 201
            barreira = Barrier(2)

            def baixar(payload):
                barreira.wait(timeout=5)
                return api.post(url, headers=admin_headers, json=payload)

            with ThreadPoolExecutor(max_workers=2) as pool:
                saidas = [dados("SAIDA", 7), dados("SAIDA", 7)]
                respostas = list(pool.map(baixar, saidas))
            assert sorted(resposta.status_code for resposta in respostas) == [201, 409]
            aceita = next(i for i, resposta in enumerate(respostas) if resposta.status_code == 201)
            reenvio = api.post(url, headers=admin_headers, json=saidas[aceita])
            assert reenvio.status_code == 201
            assert reenvio.json() == respostas[aceita].json()

            # Reenvios concorrentes também funcionam quando ambos caberiam no saldo.
            entrada = dados("ENTRADA", 2)
            with ThreadPoolExecutor(max_workers=2) as pool:
                repetidas = list(pool.map(baixar, [entrada, entrada]))
            assert [resposta.status_code for resposta in repetidas] == [201, 201]
            assert repetidas[0].json() == repetidas[1].json()
            assert api.get(f"{produto}/saldo", headers=admin_headers).json()["saldo"] == 5
            assert len(api.get(url, headers=admin_headers).json()) == 3
    finally:
        engine.dispose()


def test_migracao_0010_preserva_catalogo(tmp_path):
    url = f"sqlite:///{tmp_path / 'estoque-anterior.db'}"
    result = run("-m", "alembic", "upgrade", "0009", url=url)
    assert result.returncode == 0, result.stderr
    engine = build_engine(url)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO produtos (id, codigo, descricao, categoria, unidade, tamanho, cor, ativo) "
                "VALUES (1, 'CL-01', 'Cobre-leito', 'Cama', 'pecas', 'Casal', 'Azul', 1)"
            )
        result = run("-m", "alembic", "upgrade", "head", url=url)
        assert result.returncode == 0, result.stderr
        with engine.connect() as conn:
            produto = conn.exec_driver_sql(
                "SELECT id, codigo, tamanho, cor, saldo, estoque_iniciado FROM produtos"
            ).one()
            assert produto == (1, "CL-01", "Casal", "Azul", 0, 0)
            assert conn.exec_driver_sql("SELECT count(*) FROM movimentacoes_estoque").scalar() == 0
    finally:
        engine.dispose()
