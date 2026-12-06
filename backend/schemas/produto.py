from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator


class ProdutoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    codigo: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    descricao: Annotated[str, StringConstraints(min_length=1, max_length=150)]
    categoria: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    unidade: Literal["pecas", "kits"]
    tamanho: Annotated[str, StringConstraints(max_length=50)] = ""
    cor: Annotated[str, StringConstraints(max_length=50)] = ""

    @field_validator("codigo", mode="before")
    @classmethod
    def normalizar_codigo(cls, valor: object) -> object:
        return valor.strip().upper() if isinstance(valor, str) else valor


class ProdutoUpdate(ProdutoCreate):
    ativo: bool


class ProdutoRead(ProdutoUpdate):
    id: int
