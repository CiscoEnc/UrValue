from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.database import get_pg_connection, get_mongo_db

app = FastAPI(title="UrValue API - Arquitectura Híbrida")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/ui", StaticFiles(directory="frontend", html=True), name="frontend")

@app.get("/api/health")
def health_check():
    conn = get_pg_connection()
    cur = conn.cursor()
    cur.execute("SELECT NOW() AS hora_pg;")
    pg_time = cur.fetchone()["hora_pg"]
    cur.close()
    conn.close()

    db = get_mongo_db()
    colecciones = db.list_collection_names()

    return {
        "status": "OK",
        "postgresql": str(pg_time),
        "mongodb_colecciones": colecciones
    }