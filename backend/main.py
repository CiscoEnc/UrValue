import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.mongo_api import router as mongo_router
from backend.routes.suscripciones import router as suscripciones_router
from backend.routes.sql_crud import router as sql_router
from backend.routes.auth import router as auth_router
BASE_DIR = Path(__file__).resolve().parent.parent
from backend.routes.analytics import router as analytics_router

FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="UrValue Analytics - Backend ZMG")

origins_env = os.getenv("CORS_ORIGINS", "*")
allow_origins = (
    ["*"]
    if origins_env.strip() == "*"
    else [o.strip() for o in origins_env.split(",") if o.strip()]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "servicio": "backend-zmg"}

app.include_router(analytics_router)
app.include_router(mongo_router)
app.include_router(suscripciones_router)
app.include_router(sql_router)
app.include_router(auth_router)
if FRONTEND_DIR.exists():
    app.mount("/frontend", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")
