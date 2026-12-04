
# Ponte de entrada do sistema

import os

from fastapi import FastAPI, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse

from app.auth import get_usuario_opcional

# ==========================================
# CONFIGURAÇÃO PRINCIPAL
# ==========================================

app = FastAPI(title="Sistema de Ponto de Venda")

# Caminhos do projeto
current_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(current_dir, "static")
templates_dir = os.path.join(current_dir, "templates")

# Arquivos estáticos
app.mount(
    "/static",
    StaticFiles(directory=static_dir),
    name="static"
)

# Templates HTML
templates = Jinja2Templates(directory=templates_dir)

# ==========================================
# IMPORTAÇÃO DOS CONTROLLERS
# ==========================================

from app.controllers import auth_controller
from app.controllers import usuario_controller
from app.controllers import categoria_controller
from app.controllers import produto_controller
from app.controllers import movimentacoes_controller
from app.controllers import cliente_controller
from app.controllers import pdv_controller
from app.controllers.painel_controller import router as painel_router

# ==========================================
# INCLUSÃO DOS ROUTERS
# ==========================================

app.include_router(auth_controller.router)
app.include_router(usuario_controller.router)
app.include_router(categoria_controller.router)
app.include_router(produto_controller.router)
app.include_router(movimentacoes_controller.router)
app.include_router(cliente_controller.router)
app.include_router(pdv_controller.router)
app.include_router(painel_router)

# ==========================================
# ROTA INICIAL
# ==========================================

@app.get("/")
def tela_inicial(
    request: Request,
    usuario=Depends(get_usuario_opcional)
):
    if usuario is None:
        return templates.TemplateResponse(
            request,
            "auth/login.html",
            {"request": request}
        )

    return RedirectResponse(
        url="/pdv/",
        status_code=302
    )



from fastapi.responses import HTMLResponse

@app.exception_handler(404)
async def pagina_nao_encontrada(request: Request, exc):
    return templates.TemplateResponse(
        request,
        "erros/404.html",
        {},
        status_code=404
    )
