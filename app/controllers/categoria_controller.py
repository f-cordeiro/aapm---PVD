
from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.categoria import Categoria
from app.auth import get_admin

router = APIRouter(prefix="/categorias", tags=["Categorias"])

templates = Jinja2Templates(directory="app/templates")


# ============================================================
# LISTAGEM COM PAGINAÇÃO
# ============================================================

@router.get("/")
def listar_categorias(
    request: Request,
    pagina: int = 1,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """
    Lista todas as categorias ordenadas por nome,
    com paginação de 5 registros por página.
    """

    POR_PAGINA = 5

    # --------------------------------------------------------
    # CONTAGEM GERAL
    # --------------------------------------------------------

    total_categorias = db.query(Categoria).count()

    total_ativas = (
        db.query(Categoria)
        .filter(Categoria.ativo.is_(True))
        .count()
    )

    total_inativas = (
        db.query(Categoria)
        .filter(Categoria.ativo.is_(False))
        .count()
    )

    # --------------------------------------------------------
    # CÁLCULO DA PAGINAÇÃO
    # --------------------------------------------------------

    total_paginas = max(
        1,
        (total_categorias + POR_PAGINA - 1) // POR_PAGINA
    )

    # Garante que a página solicitada seja válida
    pagina = max(1, min(pagina, total_paginas))

    # --------------------------------------------------------
    # BUSCA DAS CATEGORIAS DA PÁGINA ATUAL
    # --------------------------------------------------------

    categorias = (
        db.query(Categoria)
        .order_by(Categoria.id.asc())
        .offset((pagina - 1) * POR_PAGINA)
        .limit(POR_PAGINA)
        .all()
    )

    # --------------------------------------------------------
    # NÚMEROS DAS PÁGINAS
    # --------------------------------------------------------

    paginas = range(
        max(1, pagina - 2),
        min(total_paginas, pagina + 2) + 1
    )

    # --------------------------------------------------------
    # LINKS DE NAVEGAÇÃO
    # --------------------------------------------------------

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

    # --------------------------------------------------------
    # ENVIO DOS DADOS PARA O TEMPLATE
    # --------------------------------------------------------

    return templates.TemplateResponse(
        request,
        "categorias/index.html",
        {
            "request": request,
            "usuario": admin,
            "categorias": categorias,

            # Indicadores gerais
            "total_categorias": total_categorias,
            "total_ativas": total_ativas,
            "total_inativas": total_inativas,

            # Paginação
            "pagina": pagina,
            "total_paginas": total_paginas,
            "paginas": paginas,

            # Links
            "url_primeira_pagina": url_primeira_pagina,
            "url_ultima_pagina": url_ultima_pagina,
            "url_anterior": url_anterior,
            "url_proxima": url_proxima,
        }
    )


# ============================================================
# CADASTRO
# ============================================================

@router.get("/nova")
def form_nova_categoria(
    request: Request,
    admin=Depends(get_admin)
):
    """Exibe o formulário de cadastro de categoria."""

    return templates.TemplateResponse(
        request,
        "categorias/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": None,
        }
    )


@router.post("/nova")
def criar_categoria(
    request: Request,
    nome: str = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Cria uma nova categoria verificando duplicidade de nome."""

    existente = db.query(Categoria).filter(
        Categoria.nome.ilike(nome)
    ).first()

    if existente:
        return templates.TemplateResponse(
            request,
            "categorias/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": None,
                "erro": "Já existe uma categoria com este nome.",
                "valores": {"nome": nome},
            },
            status_code=400
        )

    db.add(Categoria(nome=nome.strip()))
    db.commit()

    return RedirectResponse(
        url="/categorias?criado=ok",
        status_code=302
    )


# ============================================================
# EDIÇÃO
# ============================================================

@router.get("/{categoria_id}/editar")
def form_editar_categoria(
    categoria_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Exibe o formulário preenchido com os dados da categoria."""

    editando = db.query(Categoria).filter(
        Categoria.id == categoria_id
    ).first()

    if not editando:
        return RedirectResponse(
            url="/categorias",
            status_code=302
        )

    return templates.TemplateResponse(
        request,
        "categorias/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": editando,
        }
    )


@router.post("/{categoria_id}/editar")
def editar_categoria(
    categoria_id: int,
    request: Request,
    nome: str = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Atualiza o nome da categoria."""

    editando = db.query(Categoria).filter(
        Categoria.id == categoria_id
    ).first()

    if not editando:
        return RedirectResponse(
            url="/categorias",
            status_code=302
        )

    # Verifica conflito com outra categoria (ignora a própria)
    conflito = db.query(Categoria).filter(
        Categoria.nome.ilike(nome),
        Categoria.id != categoria_id
    ).first()

    if conflito:
        return templates.TemplateResponse(
            request,
            "categorias/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": editando,
                "erro": "Já existe outra categoria com este nome.",
            },
            status_code=400
        )

    editando.nome = nome.strip()
    db.commit()

    return RedirectResponse(
        url="/categorias?editado=ok",
        status_code=302
    )


# ============================================================
# ATIVAR / DESATIVAR CATEGORIA
# ============================================================

@router.post("/{categoria_id}/toggle-ativo")
def toggle_ativo(
    categoria_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """
    Ativa ou desativa uma categoria.

    Não deletamos a categoria, pois ela pode estar vinculada
    a produtos existentes. Desativar apenas impede sua
    utilização em novos cadastros de produtos.
    """

    categoria = db.query(Categoria).filter(
        Categoria.id == categoria_id
    ).first()

    if not categoria:
        return RedirectResponse(
            url="/categorias",
            status_code=302
        )

    # Bloqueia desativação se houver produtos ativos vinculados
    if categoria.ativo:

        produtos_ativos = [
            p for p in categoria.produtos if p.ativo
        ]

        if produtos_ativos:
            return RedirectResponse(
                url=(
                    f"/categorias?erro=produtos_vinculados"
                    f"&categoria={categoria.nome}"
                ),
                status_code=302
            )

    # Alterna o status da categoria
    categoria.ativo = not categoria.ativo

    db.commit()

    return RedirectResponse(
        url="/categorias",
        status_code=302
    )
