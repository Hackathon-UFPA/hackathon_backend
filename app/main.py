import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import tags
from app.const.config import settings
from app.logging_config import setup_logging
from app.openapi_exemplos import aplicar as aplicar_exemplos
from app.utils.lifespan import lifespan
from app.views import router

setup_logging()

logger = logging.getLogger("main")

app = FastAPI(
    title=settings.API_TITLE,
    version=settings.API_VERSION,
    root_path=settings.BASEPATH,
    lifespan=lifespan,
    openapi_tags=tags,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Sem isto o navegador não deixa o front ler esses cabeçalhos da resposta
    expose_headers=["X-Total-Count", "Retry-After", "Content-Disposition", "X-Exportacao-Id"],
)

app.include_router(router)


def _openapi() -> dict:
    """Gera o contrato uma vez e acrescenta os exemplos de corpo que faltam nos schemas."""
    if app.openapi_schema is None:
        app.openapi_schema = aplicar_exemplos(_gerar_openapi())
    return app.openapi_schema


_gerar_openapi = app.openapi
app.openapi = _openapi  # type: ignore[method-assign]
