
# ============================================================
# CRUD DE CLIENTES / ASSOCIADOS
# PIZZARIA COLISEU
#
# Somente administradores podem realizar alterações.
# ============================================================

import re
from sqlalchemy import case

from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.cliente import Cliente
from app.auth import get_admin


router = APIRouter(
    prefix="/clientes",
    tags=["Clientes"]
)

templates = Jinja2Templates(
    directory="app/templates"
)


# ============================================================
# FORMATAÇÃO DE TELEFONE
# Padrão brasileiro:
# Celular: (11) 99999-9999
# Fixo:    (11) 3333-4444
# ============================================================

def formatar_telefone(telefone: str | None) -> str | None:

    # Remove espaços, parênteses, traços e outros caracteres
    numeros = re.sub(r"\D", "", telefone or "")

    # Campo vazio
    if not numeros:
        return None

    # Limita a 11 dígitos (DDD + número)
    numeros = numeros[:11]

    # Telefone fixo: 10 dígitos
    if len(numeros) == 10:

        return (
            f"({numeros[:2]}) "
            f"{numeros[2:6]}-{numeros[6:]}"
        )

    # Telefone celular: 11 dígitos
    if len(numeros) == 11:

        return (
            f"({numeros[:2]}) "
            f"{numeros[2:7]}-{numeros[7:]}"
        )

    # Retorna os dígitos caso o número esteja incompleto
    return numeros


# ============================================================
# LISTAR CLIENTES
# ============================================================


@router.get("/", response_class=HTMLResponse)
def listar_clientes(
    request: Request,
    busca: str = "",
    apenas_associados: bool = False,
    pagina: int = 1,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):

    # --------------------------------------------------------
    # CONFIGURAÇÃO DA PAGINAÇÃO
    # --------------------------------------------------------

    POR_PAGINA = 5
    pagina = max(1, pagina)

    # --------------------------------------------------------
    # CONSULTA PRINCIPAL
    # --------------------------------------------------------

    query = db.query(Cliente)

    # Busca por nome ou matrícula
    if busca.strip():

        termo = busca.strip()

        query = query.filter(
            Cliente.nome.ilike(f"%{termo}%") |
            Cliente.matricula.ilike(f"%{termo}%")
        )

    # Filtro de associados
    if apenas_associados:

        query = query.filter(
            Cliente.is_associado == True
        )

    # --------------------------------------------------------
    # CONTAGEM ANTES DA PAGINAÇÃO
    # --------------------------------------------------------

    # Total de registros encontrados
    total_registros = query.count()

    # Total de páginas
    total_paginas = max(
        1,
        (total_registros + POR_PAGINA - 1) // POR_PAGINA
    )

    pagina = min(pagina, total_paginas)

    # Buscar somente os cinco registros da página atual
    clientes = (
        query
        .order_by(
            case(
                (
                    (Cliente.matricula.is_(None)) |
                    (Cliente.matricula == ""),
                    1
                ),
                else_=0
            ),
            Cliente.matricula.asc(),
            Cliente.nome.asc()
        )
        .offset((pagina - 1) * POR_PAGINA)
        .limit(POR_PAGINA)
        .all()
    )

    # --------------------------------------------------------
    # INDICADORES GERAIS
    # --------------------------------------------------------

    total_clientes = db.query(Cliente).filter(
        Cliente.ativo == True
    ).count()

    total_associados = db.query(Cliente).filter(
        Cliente.is_associado == True,
        Cliente.ativo == True
    ).count()

    total_inativos = db.query(Cliente).filter(
        Cliente.ativo == False
    ).count()

    # --------------------------------------------------------
    # NÚMEROS DAS PÁGINAS
    # --------------------------------------------------------

    inicio = max(1, pagina - 2)
    fim = min(total_paginas, pagina + 2)

    paginas = [
        {
            "numero": numero,
            "url": str(
                request.url.include_query_params(pagina=numero)
            )
        }
        for numero in range(inicio, fim + 1)
    ]

    # --------------------------------------------------------
    # TEMPLATE
    # --------------------------------------------------------

    return templates.TemplateResponse(
        request,
        "clientes/index.html",
        {
            "request": request,
            "usuario": admin,

            "clientes": clientes,

            "busca": busca,
            "apenas_associados": apenas_associados,

            "total_clientes": total_clientes,
            "total_associados": total_associados,
            "total_inativos": total_inativos,

            # Paginação
            "pagina": pagina,
            "total_paginas": total_paginas,
            "total_registros": total_registros,
            "paginas": paginas,

            "url_primeira_pagina": str(
                request.url.include_query_params(pagina=1)
            ),

            "url_ultima_pagina": str(
                request.url.include_query_params(pagina=total_paginas)
            ),

            "url_anterior": str(
                request.url.include_query_params(pagina=max(1, pagina - 1))
            ),

            "url_proxima": str(
                request.url.include_query_params(
                    pagina=min(total_paginas, pagina + 1)
                )
            )
        }
    )



# ============================================================
# FORMULÁRIO — NOVO CLIENTE
# Somente ADMIN
# ============================================================

@router.get("/novo", response_class=HTMLResponse)
def form_novo(
    request: Request,
    admin=Depends(get_admin)
):

    return templates.TemplateResponse(
        request,
        "clientes/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": None,
            "valores": None,
            "erro": None
        }
    )


# ============================================================
# CADASTRAR CLIENTE
# Somente ADMIN
# ============================================================

@router.post("/novo")
def criar(
    request: Request,
    nome: str = Form(...),
    matricula: str = Form(""),
    telefone: str = Form(""),
    is_associado: bool = Form(False),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):

    # --------------------------------------------------------
    # LIMPAR E FORMATAR DADOS
    # --------------------------------------------------------

    nome = nome.strip()
    matricula = matricula.strip()

    telefone = formatar_telefone(telefone)

    # --------------------------------------------------------
    # VERIFICAR MATRÍCULA DUPLICADA
    # --------------------------------------------------------

    if matricula:

        existente = db.query(Cliente).filter(
            Cliente.matricula == matricula
        ).first()

        if existente:

            return templates.TemplateResponse(
                request,
                "clientes/form.html",
                {
                    "request": request,
                    "usuario": admin,
                    "editando": None,
                    "erro": f"Matrícula {matricula} já cadastrada.",
                    "valores": {
                        "nome": nome,
                        "matricula": matricula,
                        "telefone": telefone,
                        "is_associado": is_associado
                    }
                },
                status_code=400
            )

    # --------------------------------------------------------
    # CRIAR CLIENTE
    # --------------------------------------------------------

    cliente = Cliente(
        nome=nome,
        matricula=matricula or None,
        telefone=telefone,
        is_associado=is_associado
    )

    db.add(cliente)

    db.commit()

    # --------------------------------------------------------
    # VOLTAR PARA LISTA
    # --------------------------------------------------------

    return RedirectResponse(
        url="/clientes?criado=ok",
        status_code=302
    )


# ============================================================
# FORMULÁRIO — EDITAR CLIENTE
# Somente ADMIN
# ============================================================

@router.get(
    "/{cliente_id}/editar",
    response_class=HTMLResponse
)
def form_editar(
    cliente_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):

    # --------------------------------------------------------
    # BUSCAR CLIENTE
    # --------------------------------------------------------

    editando = db.query(Cliente).filter(
        Cliente.id == cliente_id
    ).first()

    # --------------------------------------------------------
    # CLIENTE NÃO ENCONTRADO
    # --------------------------------------------------------

    if not editando:

        return RedirectResponse(
            url="/clientes",
            status_code=302
        )

    # --------------------------------------------------------
    # ABRIR FORMULÁRIO
    # --------------------------------------------------------

    return templates.TemplateResponse(
        request,
        "clientes/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": editando,
            "valores": None,
            "erro": None
        }
    )


# ============================================================
# EDITAR CLIENTE
# Somente ADMIN
# ============================================================

@router.post("/{cliente_id}/editar")
def editar(
    cliente_id: int,
    request: Request,
    nome: str = Form(...),
    matricula: str = Form(""),
    telefone: str = Form(""),
    is_associado: bool = Form(False),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):

    # --------------------------------------------------------
    # LIMPAR E FORMATAR DADOS
    # --------------------------------------------------------

    nome = nome.strip()
    matricula = matricula.strip()

    telefone = formatar_telefone(telefone)

    # --------------------------------------------------------
    # BUSCAR CLIENTE
    # --------------------------------------------------------

    editando = db.query(Cliente).filter(
        Cliente.id == cliente_id
    ).first()

    if not editando:

        return RedirectResponse(
            url="/clientes",
            status_code=302
        )

    # --------------------------------------------------------
    # VERIFICAR MATRÍCULA DUPLICADA
    # --------------------------------------------------------

    if matricula:

        conflito = db.query(Cliente).filter(
            Cliente.matricula == matricula,
            Cliente.id != cliente_id
        ).first()

        if conflito:

            return templates.TemplateResponse(
                request,
                "clientes/form.html",
                {
                    "request": request,
                    "usuario": admin,
                    "editando": editando,
                    "erro": f"Matrícula {matricula} já está em uso.",
                    "valores": {
                        "nome": nome,
                        "matricula": matricula,
                        "telefone": telefone,
                        "is_associado": is_associado
                    }
                },
                status_code=400
            )

    # --------------------------------------------------------
    # ATUALIZAR CLIENTE
    # --------------------------------------------------------

    editando.nome = nome
    editando.matricula = matricula or None
    editando.telefone = telefone
    editando.is_associado = is_associado

    db.commit()

    # --------------------------------------------------------
    # VOLTAR PARA LISTA
    # --------------------------------------------------------

    return RedirectResponse(
        url="/clientes?editado=ok",
        status_code=302
    )


# ============================================================
# ATIVAR / DESATIVAR CLIENTE
# Somente ADMIN
# ============================================================

@router.post("/{cliente_id}/toggle-ativo")
def toggle_ativo(
    cliente_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):

    cliente = db.query(Cliente).filter(
        Cliente.id == cliente_id
    ).first()

    if cliente:

        cliente.ativo = not cliente.ativo

        db.commit()

    return RedirectResponse(
        url="/clientes",
        status_code=302
    )
