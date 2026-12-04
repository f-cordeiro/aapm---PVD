
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.auth import get_admin

from app.models.venda import Venda, ItemVenda
from app.models.produto import Produto
from app.models.movimentacao import Movimentacao, TipoMovimentacao


router = APIRouter(prefix="/painel", tags=["Painel"])

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

templates = Jinja2Templates(directory=TEMPLATES_DIR)


# ============================================================
# PAINEL PRINCIPAL
# ============================================================

@router.get("/", response_class=HTMLResponse)
def painel_principal(
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """
    Dashboard administrativo da Pizzaria Coliseu.

    Apresenta indicadores de vendas, estoque, produtos,
    movimentações e dados para os gráficos Chart.js.
    """

    hoje = date.today()
    inicio_periodo = hoje - timedelta(days=6)
    inicio_30_dias = hoje - timedelta(days=29)

    # ========================================================
    # INDICADORES DE VENDAS DO DIA
    # ========================================================

    vendas_hoje = db.query(Venda).filter(
        func.date(Venda.criado_em) == hoje.isoformat()
    )

    total_vendas_hoje = vendas_hoje.count()

    faturamento_hoje = (
        db.query(func.coalesce(func.sum(Venda.total_liquido), 0))
        .filter(func.date(Venda.criado_em) == hoje.isoformat())
        .scalar()
    )

    # ========================================================
    # INDICADORES DE PRODUTOS E ESTOQUE
    # ========================================================

    produtos_ativos = db.query(Produto).filter(
        Produto.ativo == True
    )

    total_produtos = produtos_ativos.count()

    estoque_baixo = produtos_ativos.filter(
        Produto.estoque_atual > 0,
        Produto.estoque_atual <= 10
    ).count()

    estoque_zerado = produtos_ativos.filter(
        Produto.estoque_atual <= 0
    ).count()

    estoque_normal = produtos_ativos.filter(
        Produto.estoque_atual > 10
    ).count()

    # ========================================================
    # FATURAMENTO DOS ÚLTIMOS 7 DIAS
    # ========================================================

    faturamento_por_dia = (
        db.query(
            func.date(Venda.criado_em).label("dia"),
            func.sum(Venda.total_liquido).label("total")
        )
        .filter(
            func.date(Venda.criado_em) >= inicio_periodo.isoformat(),
            func.date(Venda.criado_em) <= hoje.isoformat()
        )
        .group_by(func.date(Venda.criado_em))
        .all()
    )

    faturamento_dict = {
        str(item.dia): float(item.total or 0)
        for item in faturamento_por_dia
    }

    grafico_faturamento_labels = []
    grafico_faturamento_valores = []

    for i in range(7):
        dia = inicio_periodo + timedelta(days=i)

        grafico_faturamento_labels.append(
            dia.strftime("%d/%m")
        )

        grafico_faturamento_valores.append(
            faturamento_dict.get(dia.isoformat(), 0)
        )

    # ========================================================
    # QUANTIDADE DE PEDIDOS DOS ÚLTIMOS 7 DIAS
    # ========================================================

    pedidos_por_dia = (
        db.query(
            func.date(Venda.criado_em).label("dia"),
            func.count(Venda.id).label("quantidade")
        )
        .filter(
            func.date(Venda.criado_em) >= inicio_periodo.isoformat(),
            func.date(Venda.criado_em) <= hoje.isoformat()
        )
        .group_by(func.date(Venda.criado_em))
        .all()
    )

    pedidos_dict = {
        str(item.dia): int(item.quantidade or 0)
        for item in pedidos_por_dia
    }

    grafico_pedidos_valores = []

    for i in range(7):
        dia = inicio_periodo + timedelta(days=i)

        grafico_pedidos_valores.append(
            pedidos_dict.get(dia.isoformat(), 0)
        )

    # ========================================================
    # PRODUTOS MAIS VENDIDOS — ÚLTIMOS 30 DIAS
    # ========================================================

    produtos_mais_vendidos = (
        db.query(
            ItemVenda.produto_nome.label("nome"),
            func.sum(ItemVenda.quantidade).label("quantidade")
        )
        .join(Venda, ItemVenda.venda_id == Venda.id)
        .filter(
            func.date(Venda.criado_em) >= inicio_30_dias.isoformat(),
            func.date(Venda.criado_em) <= hoje.isoformat()
        )
        .group_by(ItemVenda.produto_nome)
        .order_by(func.sum(ItemVenda.quantidade).desc())
        .limit(5)
        .all()
    )

    grafico_produtos_labels = [
        item.nome for item in produtos_mais_vendidos
    ]

    grafico_produtos_valores = [
        int(item.quantidade or 0)
        for item in produtos_mais_vendidos
    ]

    # ========================================================
    # MOVIMENTAÇÕES DE ESTOQUE — ÚLTIMOS 7 DIAS
    # ========================================================

    movimentacoes_periodo = (
        db.query(
            Movimentacao.tipo,
            func.sum(Movimentacao.quantidade).label("quantidade")
        )
        .filter(
            func.date(Movimentacao.criado_em) >= inicio_periodo.isoformat(),
            func.date(Movimentacao.criado_em) <= hoje.isoformat()
        )
        .group_by(Movimentacao.tipo)
        .all()
    )

    total_entradas = 0
    total_saidas = 0

    for item in movimentacoes_periodo:
        if item.tipo == TipoMovimentacao.ENTRADA:
            total_entradas = int(item.quantidade or 0)

        elif item.tipo == TipoMovimentacao.SAIDA:
            total_saidas = int(item.quantidade or 0)

    # ========================================================
    # ÚLTIMAS VENDAS
    # ========================================================

    ultimas_vendas = (
        db.query(Venda)
        .order_by(
            Venda.criado_em.desc(),
            Venda.id.desc()
        )
        .limit(5)
        .all()
    )

    # ========================================================
    # RESPOSTA DO TEMPLATE
    # ========================================================

    return templates.TemplateResponse(
        request,
        "painel/index.html",
        {
            "request": request,
            "usuario": admin,

            # Indicadores
            "faturamento_hoje": float(faturamento_hoje or 0),
            "total_vendas_hoje": total_vendas_hoje,
            "total_produtos": total_produtos,
            "estoque_baixo": estoque_baixo,
            "estoque_zerado": estoque_zerado,
            "estoque_normal": estoque_normal,

            # Gráfico de faturamento
            "grafico_faturamento_labels": grafico_faturamento_labels,
            "grafico_faturamento_valores": grafico_faturamento_valores,

            # Gráfico de pedidos
            "grafico_pedidos_valores": grafico_pedidos_valores,

            # Produtos mais vendidos
            "grafico_produtos_labels": grafico_produtos_labels,
            "grafico_produtos_valores": grafico_produtos_valores,

            # Movimentações
            "total_entradas": total_entradas,
            "total_saidas": total_saidas,

            # Últimas vendas
            "ultimas_vendas": ultimas_vendas,
        }
    )
