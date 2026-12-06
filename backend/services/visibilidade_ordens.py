from sqlalchemy import or_, true

from backend.models.ordem import Ordem
from backend.models.usuario import Usuario


def ordens_visiveis(user: Usuario):
    if user.perfil == "ADMIN":
        return true()
    return or_(Ordem.destinatario_id.is_(None), Ordem.destinatario_id == user.id)
