from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from backend.schemas.estoque import MovimentacaoRead
from backend.schemas.material import Entrada, Quantidade, Referencia

Motivo = Annotated[str, Field(min_length=1, max_length=500)]


class SolicitarMaterial(Entrada):
    request_id: UUID
    material_id: Referencia
    quantidade: Annotated[Quantidade, Field(gt=0)]
    motivo: Motivo


class MovimentarMaterialOrdem(Entrada):
    request_id: UUID
    tipo: Literal["SAIDA", "DEVOLUCAO", "ESTORNO"]
    posicao_id: Referencia
    quantidade: Annotated[Quantidade, Field(gt=0)] | None = None
    referencia_id: Referencia | None = None
    motivo: Motivo

    @model_validator(mode="after")
    def validar(self):
        if (self.tipo == "ESTORNO") != (self.quantidade is None):
            raise ValueError("Informe a quantidade para entrega ou devolução.")
        if (self.tipo != "SAIDA") != (self.referencia_id is not None):
            raise ValueError("Informe o lançamento original para devolução ou estorno.")
        return self


class MaterialResumo(Entrada):
    id: int
    material_id: int
    codigo: str
    descricao: str
    unidade: str
    solicitada: Decimal
    entregue: Decimal
    devolvida: Decimal
    consumo: Decimal
    usuario_nome: str
    motivo: str
    criado_em: datetime


class MovimentoMaterialOrdemRead(Entrada):
    id: int
    solicitacao_id: int
    posicao_id: int
    posicao: str
    lote: str
    tipo: str
    variacao: Decimal
    usuario_nome: str
    motivo: str
    origem_id: int | None
    estorno_de: int | None
    criado_em: datetime


class AcabadoOrdemCreate(Entrada):
    request_id: UUID
    produto_id: Referencia
    quantidade: Annotated[int, Field(strict=True, gt=0, le=1_000_000)] | None = None
    tipo: Literal["ENTRADA", "SAIDA", "ESTORNO"]
    motivo: Motivo
    destino: Annotated[str, Field(max_length=120)] = ""
    referencia_pedido: Annotated[str, Field(max_length=120)] = ""
    estorna_id: Referencia | None = None

    @model_validator(mode="after")
    def validar(self):
        if self.tipo == "ESTORNO":
            if self.estorna_id is None or self.quantidade is not None:
                raise ValueError("Informe o lançamento a estornar.")
        elif self.quantidade is None or self.estorna_id is not None:
            raise ValueError("Informe a quantidade a movimentar.")
        if self.tipo == "SAIDA" and not self.destino:
            raise ValueError("Informe o destino da expedição.")
        if self.tipo != "SAIDA" and (self.destino or self.referencia_pedido):
            raise ValueError("Destino e pedido são campos de expedição.")
        return self


class AcabadoMovimentoRead(MovimentacaoRead):
    ordem_id: int
    destino: str | None
    referencia_pedido: str | None


class AcabadoResumo(Entrada):
    produto_id: int | None
    confirmada: int
    expedida: int
    movimentos: list[AcabadoMovimentoRead]
