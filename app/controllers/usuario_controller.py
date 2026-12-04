
from math import ceil

from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.database import get_db
from app.models.usuarios import Usuario
from app.auth import get_admin, hash_senha

router = APIRouter(prefix="/usuarios", tags=["Usuários"])

templates = Jinja2Templates(directory="app/templates")


# ============================================================
# LISTAGEM
# ============================================================

@router.get("/")
def listar_usuarios(
    request: Request,
    pagina: int = 1,
    busca: str = "",
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Lista usuários em ordem crescente, com busca e paginação."""

    POR_PAGINA = 5

    query = db.query(Usuario)

    busca = busca.strip()

    if busca:
        termo = f"%{busca}%"

        query = query.filter(
            or_(
                Usuario.nome.ilike(termo),
                Usuario.email.ilike(termo)
            )
        )

    total_usuarios = query.count()

    total_paginas = max(1, ceil(total_usuarios / POR_PAGINA))

    pagina = max(1, min(pagina, total_paginas))

    usuarios = (
        query
        .order_by(Usuario.id.asc())
        .offset((pagina - 1) * POR_PAGINA)
        .limit(POR_PAGINA)
        .all()
    )

    paginas = range(
        max(1, pagina - 2),
        min(total_paginas, pagina + 2) + 1
    )

    url_primeira_pagina = str(
        request.url.include_query_params(pagina=1)
    )

    url_ultima_pagina = str(
        request.url.include_query_params(pagina=total_paginas)
    )

    url_anterior = str(
        request.url.include_query_params(
            pagina=max(1, pagina - 1)
        )
    )

    url_proxima = str(
        request.url.include_query_params(
            pagina=min(total_paginas, pagina + 1)
        )
    )

    return templates.TemplateResponse(
        request,
        "usuarios/index.html",
        {
            "request": request,
            "usuario": admin,
            "usuarios": usuarios,
            "busca": busca,
            "total_usuarios": total_usuarios,
            "pagina": pagina,
            "total_paginas": total_paginas,
            "paginas": paginas,
            "url_primeira_pagina": url_primeira_pagina,
            "url_ultima_pagina": url_ultima_pagina,
            "url_anterior": url_anterior,
            "url_proxima": url_proxima
        }
    )


# ============================================================
# CADASTRO
# ============================================================

@router.get("/novo")
def form_novo_usuario(
    request: Request,
    admin=Depends(get_admin)
):
    return templates.TemplateResponse(
        request,
        "usuarios/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": None
        }
    )


@router.post("/novo")
def criar_usuario(
    request: Request,
    nome: str = Form(...),
    email: str = Form(...),
    senha: str = Form(...),
    role: str = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    existente = db.query(Usuario).filter(
        Usuario.email == email
    ).first()

    if existente:
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": None,
                "erro": "Este e-mail já está cadastrado.",
                "valores": {
                    "nome": nome,
                    "email": email,
                    "role": role
                }
            },
            status_code=400
        )

    if role not in ("admin", "operador"):
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": None,
                "erro": "Perfil de acesso inválido.",
                "valores": {
                    "nome": nome,
                    "email": email,
                    "role": role
                }
            },
            status_code=400
        )

    novo = Usuario(
        nome=nome,
        email=email,
        senha_hash=hash_senha(senha),
        role=role,
    )

    db.add(novo)
    db.commit()

    return RedirectResponse(
        url="/usuarios/?criado=ok",
        status_code=302
    )


# ============================================================
# EDIÇÃO
# ============================================================

@router.get("/{usuario_id}/editar")
def form_editar_usuario(
    usuario_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    editando = db.query(Usuario).filter(
        Usuario.id == usuario_id
    ).first()

    if not editando:
        return RedirectResponse(
            url="/usuarios/",
            status_code=302
        )

    return templates.TemplateResponse(
        request,
        "usuarios/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": editando
        }
    )


@router.post("/{usuario_id}/editar")
def editar_usuario(
    usuario_id: int,
    request: Request,
    nome: str = Form(...),
    email: str = Form(...),
    role: str = Form(...),
    senha: str = Form(""),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    editando = db.query(Usuario).filter(
        Usuario.id == usuario_id
    ).first()

    if not editando:
        return RedirectResponse(
            url="/usuarios/",
            status_code=302
        )

    conflito = db.query(Usuario).filter(
        Usuario.email == email,
        Usuario.id != usuario_id
    ).first()

    if conflito:
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": editando,
                "erro": "Este e-mail já está em uso por outro usuário.",
            },
            status_code=400
        )

    if role not in ("admin", "operador"):
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": editando,
                "erro": "Perfil de acesso inválido.",
            },
            status_code=400
        )

    editando.nome = nome
    editando.email = email
    editando.role = role

    if senha.strip():
        editando.senha_hash = hash_senha(senha)

    db.commit()

    return RedirectResponse(
        url="/usuarios/?editado=ok",
        status_code=302
    )


# ============================================================
# ATIVAR / DESATIVAR
# ============================================================

@router.post("/{usuario_id}/toggle-ativo")
def toggle_ativo(
    usuario_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """
    Permite alterar o status somente de operadores.

    Administradores não podem ser ativados ou desativados
    por esta rota.
    """

    usuario_alvo = db.query(Usuario).filter(
        Usuario.id == usuario_id
    ).first()

    if not usuario_alvo:
        return RedirectResponse(
            url="/usuarios/?erro=nao_encontrado",
            status_code=302
        )

    # Protege qualquer conta administrativa
    if usuario_alvo.role == "admin":
        return RedirectResponse(
            url="/usuarios/?erro=admin_protegido",
            status_code=302
        )

    # Impede autodesativação
    if usuario_alvo.email == admin.get("sub"):
        return RedirectResponse(
            url="/usuarios/?erro=autoproprio",
            status_code=302
        )

    usuario_alvo.ativo = not usuario_alvo.ativo

    db.commit()

    if usuario_alvo.ativo:
        return RedirectResponse(
            url="/usuarios/?ativado=ok",
            status_code=302
        )

    return RedirectResponse(
        url="/usuarios/?desativado=ok",
        status_code=302
    )
