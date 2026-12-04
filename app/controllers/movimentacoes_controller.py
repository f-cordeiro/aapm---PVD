
from math import ceil

from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.movimentacao import Movimentacao, TipoMovimentacao
from app.models.produto import Produto
from app.auth import get_usuario_logado, get_admin


router = APIRouter(prefix="/movimentacoes", tags=["Movimentações"])

templates = Jinja2Templates(directory="app/templates")

POR_PAGINA = 5


# ============================================================
# HISTÓRICO GERAL — somente admin
# ============================================================

@router.get("/", response_class=HTMLResponse)
def listar_movimentacoes(
    request: Request,
    produto_id: int = 0,
    tipo: str = "",
    pagina: int = 1,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """
    Exibe o histórico de movimentações com filtros e paginação.
    Acessível apenas por administradores.
    """

    # ----------------------------------------------------------
    # CONSULTA BASE
    # ----------------------------------------------------------

    query = db.query(Movimentacao)

    # Filtro por produto
    if produto_id:
        query = query.filter(
            Movimentacao.produto_id == produto_id
        )

    # Filtro por tipo
    if tipo in ("entrada", "saida", "cancelamento", "ajuste"):
        query = query.filter(
            Movimentacao.tipo == tipo
        )

    # ----------------------------------------------------------
    # INDICADORES GERAIS DOS RESULTADOS FILTRADOS
    # ----------------------------------------------------------

    total_movimentacoes = query.count()

    total_entradas = query.filter(
        Movimentacao.tipo == TipoMovimentacao.ENTRADA
    ).count()

    total_saidas = query.filter(
        Movimentacao.tipo == TipoMovimentacao.SAIDA
    ).count()

    # ----------------------------------------------------------
    # PAGINAÇÃO
    # ----------------------------------------------------------

    total_paginas = max(
        1,
        ceil(total_movimentacoes / POR_PAGINA)
    )

    # Impede páginas inválidas
    pagina = max(1, min(pagina, total_paginas))

    offset = (pagina - 1) * POR_PAGINA

    # Navegação de páginas próximas
    paginas = range(
        max(1, pagina - 2),
        min(total_paginas, pagina + 2) + 1
    )

    # ----------------------------------------------------------
    # URLs DE PAGINAÇÃO
    # Preserva os filtros selecionados
    # ----------------------------------------------------------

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

    # ----------------------------------------------------------
    # BUSCA DOS REGISTROS DA PÁGINA ATUAL
    # ----------------------------------------------------------

    movimentacoes = (
        query
        .order_by(
            Movimentacao.criado_em.desc(),
            Movimentacao.id.desc()
        )
        .offset(offset)
        .limit(POR_PAGINA)
        .all()
    )

    # Produtos disponíveis para os filtros
    produtos = (
        db.query(Produto)
        .filter(Produto.ativo == True)
        .order_by(Produto.nome.asc())
        .all()
    )

    # ----------------------------------------------------------
    # RENDERIZAÇÃO
    # ----------------------------------------------------------

    return templates.TemplateResponse(
        request,
        "movimentacoes/index.html",
        {
            "request": request,
            "usuario": admin,

            "movimentacoes": movimentacoes,
            "produtos": produtos,

            "produto_id": produto_id,
            "tipo": tipo,

            # Indicadores
            "total_movimentacoes": total_movimentacoes,
            "total_entradas": total_entradas,
            "total_saidas": total_saidas,

            # Paginação
            "pagina": pagina,
            "total_paginas": total_paginas,
            "paginas": paginas,

            "url_primeira_pagina": url_primeira_pagina,
            "url_ultima_pagina": url_ultima_pagina,
            "url_anterior": url_anterior,
            "url_proxima": url_proxima,
        }
    )


# ============================================================
# REGISTRAR MOVIMENTAÇÃO
# ============================================================

@router.get("/nova")
def form_nova_movimentacao(
    request: Request,
    produto_id: int = 0,
    db: Session = Depends(get_db),
    usuario=Depends(get_usuario_logado)
):
    """
    Exibe o formulário de registro de movimentação.
    """

    produtos = (
        db.query(Produto)
        .filter(Produto.ativo == True)
        .all()
    )

    return templates.TemplateResponse(
        request,
        "movimentacoes/form.html",
        {
            "request": request,
            "usuario": usuario,
            "produtos": produtos,
            "produto_id": produto_id,
            "tipos": TipoMovimentacao,
        }
    )


@router.post("/nova")
def registrar_movimentacao(
    request: Request,
    produto_id: int = Form(...),
    tipo: str = Form(...),
    quantidade: int = Form(...),
    preco_unitario: float = Form(...),
    observacao: str = Form(""),
    db: Session = Depends(get_db),
    usuario=Depends(get_usuario_logado)
):
    """
    Registra a movimentação e atualiza o estoque do produto
    em uma única transação.
    """

    produtos = (
        db.query(Produto)
        .filter(Produto.ativo == True)
        .all()
    )

    # ----------------------------------------------------------
    # VALIDAÇÃO DO TIPO
    # ----------------------------------------------------------

    if tipo not in (
        TipoMovimentacao.ENTRADA,
        TipoMovimentacao.SAIDA
    ):
        return templates.TemplateResponse(
            request,
            "movimentacoes/form.html",
            {
                "request": request,
                "usuario": usuario,
                "produtos": produtos,
                "produto_id": produto_id,
                "tipos": TipoMovimentacao,
                "erro": "Tipo de movimentação inválido.",
            },
            status_code=400
        )

    # ----------------------------------------------------------
    # VALIDAÇÃO DA QUANTIDADE
    # ----------------------------------------------------------

    if quantidade <= 0:
        return templates.TemplateResponse(
            request,
            "movimentacoes/form.html",
            {
                "request": request,
                "usuario": usuario,
                "produtos": produtos,
                "produto_id": produto_id,
                "tipos": TipoMovimentacao,
                "erro": "A quantidade deve ser maior que zero.",
            },
            status_code=400
        )

    # ----------------------------------------------------------
    # BUSCA DO PRODUTO
    # ----------------------------------------------------------

    produto = (
        db.query(Produto)
        .filter(Produto.id == produto_id)
        .with_for_update()
        .first()
    )

    if not produto:
        return RedirectResponse(
            url="/movimentacoes/nova",
            status_code=302
        )

    # ----------------------------------------------------------
    # VALIDAÇÃO DO ESTOQUE
    # ----------------------------------------------------------

    if (
        tipo == TipoMovimentacao.SAIDA
        and quantidade > produto.estoque_atual
    ):
        return templates.TemplateResponse(
            request,
            "movimentacoes/form.html",
            {
                "request": request,
                "usuario": usuario,
                "produtos": produtos,
                "produto_id": produto_id,
                "tipos": TipoMovimentacao,
                "erro": (
                    f"Estoque insuficiente. "
                    f"Disponível: {produto.estoque_atual} unidade(s)."
                ),
            },
            status_code=400
        )

    # ----------------------------------------------------------
    # ATUALIZAÇÃO DO ESTOQUE
    # ----------------------------------------------------------

    if tipo == TipoMovimentacao.ENTRADA:
        produto.estoque_atual += quantidade
    else:
        produto.estoque_atual -= quantidade

    # ----------------------------------------------------------
    # REGISTRO DA MOVIMENTAÇÃO
    # ----------------------------------------------------------

    movimentacao = Movimentacao(
        tipo=tipo,
        quantidade=quantidade,
        preco_unitario=preco_unitario,
        observacao=observacao or None,
        produto_id=produto_id,
        usuario_id=usuario.get("id"),
    )

    db.add(movimentacao)
    db.commit()

    return RedirectResponse(
        url=f"/produtos/{produto_id}?movimentacao=ok",
        status_code=302
    )


# ============================================================
# HISTÓRICO POR PRODUTO — acessível por qualquer logado
# ============================================================

@router.get("/produto/{produto_id}")
def historico_produto(
    produto_id: int,
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(get_usuario_logado)
):
    """
    Exibe o histórico de movimentações de um produto específico
    com o resumo de entradas, saídas e saldo.
    """

    produto = (
        db.query(Produto)
        .filter(Produto.id == produto_id)
        .first()
    )

    if not produto:
        return RedirectResponse(
            url="/produtos",
            status_code=302
        )

    movimentacoes = (
        db.query(Movimentacao)
        .filter(Movimentacao.produto_id == produto_id)
        .order_by(
            Movimentacao.criado_em.desc(),
            Movimentacao.id.desc()
        )
        .all()
    )

    # ----------------------------------------------------------
    # RESUMO DO HISTÓRICO
    # ----------------------------------------------------------

    total_entradas = sum(
        m.quantidade
        for m in movimentacoes
        if m.tipo == TipoMovimentacao.ENTRADA
    )

    total_saidas = sum(
        m.quantidade
        for m in movimentacoes
        if m.tipo == TipoMovimentacao.SAIDA
    )

    return templates.TemplateResponse(
        request,
        "movimentacoes/historico.html",
        {
            "request": request,
            "usuario": usuario,
            "produto": produto,
            "movimentacoes": movimentacoes,
            "total_entradas": total_entradas,
            "total_saidas": total_saidas,
        }
    )


# ============================================================
# DASHBOARD
# ============================================================

@router.get("/dashboard")
def dashboard(request: Request):

    return templates.TemplateResponse(
        request,
        "movimentacoes/dashboard.html",
        {
            "request": request
        }
    )
