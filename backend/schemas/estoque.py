from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

TipoMovimento = Literal["SALDO_INICIAL", "ENTRADA", "SAIDA", "PERDA", "AJUSTE"]


class MovimentacaoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    request_id: UUID
    tipo: TipoMovimento
    quantidade: Annotated[int, Field(strict=True, ge=-1_000_000, le=1_000_000)]
    motivo: Annotated[str, Field(min_length=1, max_length=500)]
    corrige_movimentacao_id: Annotated[int, Field(gt=0)] | None = None

    @model_validator(mode="after")
    def validar_movimento(self) -> Self:
        if self.tipo == "AJUSTE":
            if self.quantidade == 0:
                raise ValueError("Informe uma quantidade diferente de zero para o ajuste.")
        else:
            minimo = 0 if self.tipo == "SALDO_INICIAL" else 1
            if self.quantidade < minimo:
                raise ValueError("Quantidade inválida para o tipo de movimentação.")
            if self.corrige_movimentacao_id is not None:
                raise ValueError("Use um ajuste para corrigir uma movimentação.")
        return self


class MovimentacaoRead(BaseModel):
    id: int
    produto_id: int
    ordem_id: int | None = None
    destino: str | None = None
    referencia_pedido: str | None = None
    usuario_id: int
    usuario_nome: str
    request_id: UUID
    tipo: TipoMovimento
    quantidade: int
    variacao: int
    saldo_resultante: int
    motivo: str
    criado_em: datetime
    corrige_movimentacao_id: int | None


class SaldoRead(BaseModel):
    id: int
    codigo: str
    descricao: str
    categoria: str
    unidade: str
    tamanho: str
    cor: str
    ativo: bool
    saldo: int
    estoque_iniciado: bool
