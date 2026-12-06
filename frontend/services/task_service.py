import requests


class APIError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class TaskService:
    def __init__(self, api_url: str):
        self.api_url = api_url.rstrip("/")

    def _request(self, method: str, path: str, token: str | None = None, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = requests.request(
                method, f"{self.api_url}{path}", headers=headers, timeout=10, **kwargs
            )
        except requests.RequestException:
            raise APIError(
                "Não foi possível conectar à API. Verifique a conexão e tente novamente."
            ) from None
        if response.status_code >= 400:
            messages = {
                400: "Senha atual incorreta ou dados inválidos. Confira e tente novamente.",
                401: "Credenciais inválidas ou sessão expirada. Entre novamente.",
                403: "Acesso não permitido. Solicite acesso ao responsável.",
                404: "Registro não encontrado. Atualize a página.",
                409: "Nome de usuário já cadastrado.",
                422: "Dados inválidos. Confira os campos informados.",
            }
            detalhe_operacional = (
                path.startswith("/ordens") or "senha" in path
            ) and response.status_code in {400, 403, 404, 409, 422}
            detalhe_estoque = path.startswith(("/estoque/", "/admin/produtos")) and (
                response.status_code in {403, 404, 409, 422}
            )
            if detalhe_operacional or detalhe_estoque:
                try:
                    detail = response.json().get("detail")
                    if isinstance(detail, str):
                        messages[response.status_code] = detail
                except ValueError:
                    pass
            raise APIError(
                messages.get(
                    response.status_code,
                    "A API não conseguiu concluir a operação. Tente novamente.",
                ),
                response.status_code,
            )
        try:
            return response.json()
        except ValueError:
            raise APIError("Resposta inválida da API. Tente novamente.") from None

    def login(self, username: str, password: str):
        return self._request("POST", "/token", data={"username": username, "password": password})

    def listar(self, token: str):
        return self._request("GET", "/tarefas", token)

    def criar(self, titulo: str, prioridade: str, token: str):
        return self._request(
            "POST", "/tarefas", token, json={"titulo": titulo, "prioridade": prioridade}
        )

    def concluir(self, tarefa_id: int, token: str):
        return self._request("PATCH", f"/tarefas/{tarefa_id}/concluir", token)

    def deletar(self, tarefa_id: int, token: str):
        return self._request("DELETE", f"/tarefas/{tarefa_id}", token)

    def me(self, token: str):
        return self._request("GET", "/usuarios/me", token)

    def autorizacao_senha(self, token):
        return self._request("GET", "/usuarios/me/autorizacao-senha", token)

    def solicitar_senha(self, token):
        return self._request("POST", "/usuarios/me/autorizacao-senha", token)

    def autorizacoes_senha(self, token):
        return self._request("GET", "/admin/autorizacoes-senha", token)

    def decidir_senha(self, ident, permitir, versao, token):
        return self._request(
            "POST",
            f"/admin/funcionarios/{ident}/autorizacao-senha",
            token,
            json={"permitir": permitir, "versao": versao},
        )

    def detalhe_ordem(self, ident, token):
        return self._request("GET", f"/ordens/{ident}", token)

    def setores(self, token: str):
        return self._request("GET", "/setores", token)

    def produtos(self, token):
        return self._request("GET", "/admin/produtos", token)

    def criar_produto(self, data, token):
        return self._request("POST", "/admin/produtos", token, json=data)

    def atualizar_produto(self, produto_id, data, token):
        return self._request("PUT", f"/admin/produtos/{produto_id}", token, json=data)

    def saldos_estoque(self, token):
        produtos = []
        cursor = 0
        while True:
            pagina = self._request(
                "GET", "/estoque/produtos", token, params={"depois_de": cursor, "limite": 100}
            )
            produtos.extend(pagina)
            if len(pagina) < 100:
                return produtos
            cursor = pagina[-1]["id"]

    def extrato_estoque(self, produto_id, token, **params):
        return self._request(
            "GET", f"/estoque/produtos/{produto_id}/movimentacoes", token, params=params
        )

    def movimentar_estoque(self, produto_id, data, token):
        return self._request(
            "POST", f"/estoque/produtos/{produto_id}/movimentacoes", token, json=data
        )

    def materiais(self, token):
        return self._request("GET", "/estoque/materiais", token)

    def criar_material(self, dados, token):
        return self._request("POST", "/estoque/materiais", token, json=dados)

    def posicoes_material(self, material_id, token):
        return self._request("GET", f"/estoque/materiais/{material_id}/posicoes", token)

    def criar_posicao_material(self, material_id, dados, token):
        return self._request(
            "POST", f"/estoque/materiais/{material_id}/posicoes", token, json=dados
        )

    def extrato_material(self, material_id, token, **params):
        return self._request(
            "GET", f"/estoque/materiais/{material_id}/movimentacoes", token, params=params
        )

    def movimentar_material(self, material_id, dados, token):
        return self._request(
            "POST", f"/estoque/materiais/{material_id}/movimentacoes", token, json=dados
        )

    def nota_material(self, material_id, movimento_id, token):
        return self._request(
            "GET", f"/estoque/materiais/{material_id}/movimentacoes/{movimento_id}/nota", token
        )

    def catalogo_material_ordem(self, ordem_id, token):
        return self._request("GET", f"/ordens/{ordem_id}/materiais/catalogo", token)

    def materiais_ordem(self, ordem_id, token):
        return self._request("GET", f"/ordens/{ordem_id}/materiais", token)

    def extrato_material_ordem(self, ordem_id, token):
        return self._request("GET", f"/ordens/{ordem_id}/materiais/movimentacoes", token)

    def solicitar_material_ordem(self, ordem_id, dados, token):
        return self._request("POST", f"/ordens/{ordem_id}/materiais", token, json=dados)

    def movimentar_material_ordem(self, ordem_id, solicitacao_id, dados, token):
        return self._request(
            "POST",
            f"/ordens/{ordem_id}/materiais/{solicitacao_id}/movimentacoes",
            token,
            json=dados,
        )

    def acabados_ordem(self, ordem_id, token):
        return self._request("GET", f"/ordens/{ordem_id}/acabados", token)

    def movimentar_acabado_ordem(self, ordem_id, dados, token):
        return self._request("POST", f"/ordens/{ordem_id}/acabados", token, json=dados)

    def produtividade(self, dia, token):
        return self._request("GET", "/produtividade", token, params={"dia": dia.isoformat()})

    def registrar_producao(self, dados, token):
        return self._request("POST", "/produtividade", token, json=dados)

    def sinais_producao(self, token):
        return self._request("GET", "/produtividade/sinais", token)

    def funcionarios(self, token: str):
        return self._request("GET", "/admin/funcionarios", token)

    def criar_funcionario(self, data: dict, token: str):
        return self._request("POST", "/admin/funcionarios", token, json=data)

    def atualizar_funcionario(self, usuario_id: int, data: dict, token: str):
        return self._request("PATCH", f"/admin/funcionarios/{usuario_id}", token, json=data)

    def redefinir_senha(self, usuario_id: int, password: str, token: str):
        return self._request(
            "POST", f"/admin/funcionarios/{usuario_id}/senha", token, json={"password": password}
        )

    def minha_senha(self, current_password: str, password: str, token: str):
        return self._request(
            "POST",
            "/usuarios/me/senha",
            token,
            json={"current_password": current_password, "password": password},
        )

    def ordens(self, token: str, **params):
        return self._request("GET", "/ordens", token, params=params)

    def criar_ordem(self, data: dict, token: str):
        return self._request("POST", "/ordens", token, json=data)

    def historico_ordem(self, ident: int, token: str):
        return self._request("GET", f"/ordens/{ident}/historico", token)

    def etapa_ordem(self, ident: int, data: dict, token: str):
        return self._request("PATCH", f"/ordens/{ident}/etapa", token, json=data)

    def coletar_ordem(self, ident: int, data: dict, token: str):
        return self._request("POST", f"/ordens/{ident}/coleta", token, json=data)

    def cancelar_ordem(self, ident: int, data: dict, token: str):
        return self._request("POST", f"/ordens/{ident}/cancelamento", token, json=data)

    def notificacoes(self, token: str, **params):
        return self._request("GET", "/notificacoes", token, params=params)

    def ler_notificacao(self, ident: int, token: str):
        return self._request("PATCH", f"/notificacoes/{ident}/lida", token)

    def meu_telefone(self, telefone: str, token: str):
        return self._request("PATCH", "/usuarios/me/telefone", token, json={"telefone": telefone})

    def todas_tarefas(self, token: str, **params):
        return self._request("GET", "/admin/tarefas", token, params=params)

    def pagina_ordens(self, token: str, **params):
        return self._request("GET", "/ordens/pagina", token, params=params)

    def sair(self, token):
        return self._request("POST", "/sessoes/sair", token)

    def estado(self, token):
        return self._request("GET", "/sessoes/estado", token)

    def salvar_estado(self, token, state):
        return self._request("PUT", "/sessoes/estado", token, json={"state": state})
