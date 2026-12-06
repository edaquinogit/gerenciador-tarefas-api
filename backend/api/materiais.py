from base64 import b64encode

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from backend.core.security import get_current_user
from backend.database.connection import get_session
from backend.models import Material, MovimentoMaterial, NotaMaterial, PosicaoMaterial, Usuario
from backend.schemas.material import (
    MaterialCreate,
    MaterialRead,
    MovimentoCreate,
    MovimentoRead,
    PosicaoCreate,
    PosicaoRead,
)
from backend.services import materiais


def permitir_materiais(usuario: Usuario = Depends(get_current_user)) -> Usuario:
    if usuario.perfil != "ADMIN":
        raise HTTPException(403, "O estoque de materiais é restrito à administração.")
    return usuario


router = APIRouter(
    prefix="/estoque/materiais", tags=["Estoque"], dependencies=[Depends(permitir_materiais)]
)


@router.get("", response_model=list[MaterialRead])
def listar_materiais(session: Session = Depends(get_session)):
    return session.exec(select(Material).order_by(Material.codigo)).all()


@router.post("", response_model=MaterialRead, status_code=201)
def criar_material(dados: MaterialCreate, session: Session = Depends(get_session)):
    codigo = dados.codigo.upper()
    if len(codigo) > 64:
        raise HTTPException(422, "O código deve ter no máximo 64 caracteres.")
    material = Material.model_validate(dados, update={"codigo": codigo})
    session.add(material)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if session.exec(select(Material.id).where(Material.codigo == codigo)).first():
            raise HTTPException(409, "Código de material já cadastrado.") from None
        raise
    session.refresh(material)
    return material


def ler_posicao(posicao: PosicaoMaterial) -> PosicaoRead:
    return PosicaoRead(
        **posicao.model_dump(exclude={"saldo"}), saldo=materiais.quantidade_exibida(posicao.saldo)
    )


def buscar_material(session: Session, material_id: int) -> Material:
    material = session.get(Material, material_id)
    if material is None:
        raise HTTPException(404, "Material não encontrado.")
    return material


@router.get("/{material_id}/posicoes", response_model=list[PosicaoRead])
def listar_posicoes(material_id: int, session: Session = Depends(get_session)):
    buscar_material(session, material_id)
    posicoes = session.exec(
        select(PosicaoMaterial)
        .where(PosicaoMaterial.material_id == material_id)
        .order_by(PosicaoMaterial.codigo)
    )
    return [ler_posicao(posicao) for posicao in posicoes]


@router.post("/{material_id}/posicoes", response_model=PosicaoRead, status_code=201)
def criar_posicao(material_id: int, dados: PosicaoCreate, session: Session = Depends(get_session)):
    material = buscar_material(session, material_id)
    if (material.categoria == "TECIDO") != (dados.tipo in {"ROLO", "RETALHO"}):
        raise HTTPException(422, "Use rolo ou retalho para tecidos, ou posição geral para insumos.")
    codigo = dados.codigo.upper()
    if len(codigo) > 64:
        raise HTTPException(422, "O código deve ter no máximo 64 caracteres.")
    posicao = PosicaoMaterial.model_validate(
        dados, update={"material_id": material_id, "codigo": codigo}
    )
    session.add(posicao)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if session.exec(
            select(PosicaoMaterial.id).where(
                PosicaoMaterial.material_id == material_id, PosicaoMaterial.codigo == codigo
            )
        ).first():
            raise HTTPException(409, "Código de posição já cadastrado neste material.") from None
        raise
    session.refresh(posicao)
    return ler_posicao(posicao)


@router.get("/{material_id}/movimentacoes", response_model=list[MovimentoRead])
def extrato(
    material_id: int,
    posicao_id: int | None = Query(None, gt=0),
    antes_de: int | None = Query(None, gt=0),
    limite: int = Query(30, ge=1, le=100),
    session: Session = Depends(get_session),
):
    buscar_material(session, material_id)
    consulta = (
        select(MovimentoMaterial, NotaMaterial.movimento_id)
        .join(PosicaoMaterial)
        .outerjoin(NotaMaterial, NotaMaterial.movimento_id == MovimentoMaterial.id)
        .where(PosicaoMaterial.material_id == material_id)
    )
    if posicao_id is not None:
        consulta = consulta.where(MovimentoMaterial.posicao_id == posicao_id)
    if antes_de is not None:
        consulta = consulta.where(MovimentoMaterial.id < antes_de)
    resultados = session.exec(consulta.order_by(MovimentoMaterial.id.desc()).limit(limite))
    return [
        materiais.ler_movimento(movimento, anexo is not None) for movimento, anexo in resultados
    ]


@router.post("/{material_id}/movimentacoes", response_model=MovimentoRead, status_code=201)
def movimentar(
    material_id: int,
    dados: MovimentoCreate,
    session: Session = Depends(get_session),
    usuario: Usuario = Depends(permitir_materiais),
):
    return materiais.movimentar(session, material_id, dados, usuario)


@router.get("/{material_id}/movimentacoes/{movimento_id}/nota")
def nota(material_id: int, movimento_id: int, session: Session = Depends(get_session)):
    pdf = session.exec(
        select(NotaMaterial.pdf)
        .join(MovimentoMaterial)
        .join(PosicaoMaterial)
        .where(
            NotaMaterial.movimento_id == movimento_id, PosicaoMaterial.material_id == material_id
        )
    ).first()
    if pdf is None:
        raise HTTPException(404, "Nota fiscal não encontrada nesta movimentação.")
    return {"pdf_base64": b64encode(pdf).decode("ascii")}
