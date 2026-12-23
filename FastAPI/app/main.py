import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

import app.models  # noqa: F401
from app.api.v1.api import api_router
from app.core.config import settings
from app.core.limiter import limiter
from app.db.database import Base, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.AUTO_CREATE_TABLES:
        Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "postgresql":
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS expo_push_token VARCHAR(255)")
                )
        except Exception as e:
            print(f"Migration error: {e}")
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url="/api/v1/openapi.json",
    lifespan=lifespan,
)

# Montar archivos estáticos
base_dir = os.path.dirname(os.path.abspath(__file__))
grandparent_dir = os.path.dirname(os.path.dirname(base_dir))
flask_static_path = os.path.join(grandparent_dir, "Flask", "static")

if os.path.exists(flask_static_path):
    static_dir = flask_static_path
else:
    static_dir = "static"

os.makedirs(os.path.join(static_dir, "uploads"), exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=["*"])
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)

origins = settings.cors_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials="*" not in origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RateLimitExceeded)
def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={
            "error": "Demasiadas solicitudes",
            "mensaje": "Has excedido el limite permitido. Intenta mas tarde.",
            "detalle": str(exc.detail),
        },
    )


# Incluyendo los routers
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
@limiter.exempt
def health_check():
    return {"status": "ok", "service": "priority-pulse-api"}


@app.get("/")
def root():
    return {"message": "Bienvenido a Priority Pulse API", "docs": "/docs"}
