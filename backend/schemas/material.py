from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Categoria = Literal["TECIDO", "AVIAMENTO", "EMBALAGEM"]
Unidade = Literal["m", "kg", "un"]
Posicao = Literal["ROLO", "RETALHO", "GERAL"]
Tipo = Literal["SALDO_INICIAL", "ENTRADA", "SAIDA", "DEVOLUCAO", "PERDA", "AJUSTE", "ESTORNO"]
Quantidade = Annotated[
    Decimal, Field(ge=0, le=Decimal("2147483.647"), decimal_places=3, allow_inf_nan=False)
]
Referencia = Annotated[int, Field(gt=0)]
MAX_PDF_BYTES = 2 * 1024 * 1024


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MaterialCreate(Entrada):
    codigo: Annotated[str, Field(min_length=1, max_length=64)]
    descricao: Annotated[str, Field(min_length=1, max_length=150)]
    categoria: Categoria
    unidade: Unidade
    tipo_tecido: Annotated[str, Field(max_length=80)] = ""
    cor: Annotated[str, Field(max_length=80)] = ""
    largura_mm: Annotated[int, Field(gt=0, le=100_000)] | None = None

    @model_validator(mode="after")
    def validar_categoria(self) -> Self:
        if self.categoria == "TECIDO":
            if not self.tipo_tecido or not self.cor or self.largura_mm is None:
                raise ValueError("Informe o tipo, a cor e a largura do tecido.")
        elif self.tipo_tecido or self.largura_mm is not None:
            raise ValueError("Tipo de tecido e largura são campos exclusivos para tecidos.")
        return self


class MaterialRead(MaterialCreate):
    id: int


class PosicaoCreate(Entrada):
    codigo: Annotated[str, Field(min_length=1, max_length=64)]
    localizacao: Annotated[str, Field(min_length=1, max_length=120)]
    lote: Annotated[str, Field(max_length=80)] = ""
    tipo: Posicao


class PosicaoRead(PosicaoCreate):
    id: int
    material_id: int
    saldo: Decimal
    iniciado: bool


class MovimentoCreate(Entrada):
    request_id: UUID
    posicao_id: Referencia
    tipo: Tipo
    quantidade: Quantidade | None = None
    saldo_conferido: Quantidade | None = None
    motivo: Annotated[str, Field(min_length=1, max_length=500)]
    fornecedor: Annotated[str, Field(max_length=150)] = ""
    nota_fiscal: Annotated[str, Field(max_length=80)] = ""
    pdf_base64: Annotated[str, Field(max_length=4 * ((MAX_PDF_BYTES + 2) // 3))] | None = None
    destino: Annotated[str, Field(max_length=120)] = ""
    referencia_id: Referencia | None = None

    @model_validator(mode="after")
    def validar_tipo(self) -> Self:
        if self.tipo == "ESTORNO":
            if self.quantidade is not None:
                raise ValueError("A quantidade do estorno é calculada pela movimentação original.")
        elif self.quantidade is None or (
            self.quantidade == 0 and self.tipo not in {"SALDO_INICIAL", "AJUSTE"}
        ):
            raise ValueError("Informe uma quantidade válida para a movimentação.")
        if (self.tipo == "AJUSTE") != (self.saldo_conferido is not None):
            raise ValueError("Informe o saldo consultado para ajustar pela contagem física.")
        if (self.tipo in {"DEVOLUCAO", "ESTORNO"}) != (self.referencia_id is not None):
            raise ValueError("Informe a movimentação original para devolução ou estorno.")
        if self.tipo == "ENTRADA":
            if not self.fornecedor or (self.pdf_base64 is not None and not self.nota_fiscal):
                raise ValueError("Informe o fornecedor e identifique a nota se houver anexo.")
        elif self.fornecedor or self.nota_fiscal or self.pdf_base64 is not None:
            raise ValueError("Dados da nota e do fornecedor são exclusivos para entradas.")
        if (self.tipo == "SAIDA") != bool(self.destino):
            raise ValueError("Informe o destino da saída.")
        return self


class MovimentoRead(BaseModel):
    id: int
    solicitacao_id: int | None = None
    posicao_id: int
    tipo: Tipo
    variacao: Decimal
    saldo_resultante: Decimal
    usuario_nome: str
    motivo: str
    fornecedor: str
    nota_fiscal: str
    tem_anexo: bool
    destino: str
    origem_id: int | None
    estorno_de: int | None
    criado_em: datetime
