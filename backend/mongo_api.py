"""
mongo_api.py
Endpoints REST (GET, POST, PUT, DELETE) para las colecciones de MongoDB de
UrValue Analytics: logs_auditoria, logs_acceso, reportes_contenido y
caracteristicas.

Como se conecta al backend del equipo:
    from backend.mongo_api import router as mongo_router
    app.include_router(mongo_router)

Para correrlo solo, para probarlo:
    uvicorn backend.mongo_api:app --reload
    y abrir http://localhost:8000/mongo

Variables de entorno (.env):
    MONGO_URI  (por defecto mongodb://localhost:27017)
    MONGO_DB   (por defecto urvalue)
    DB_*       conexion a PostgreSQL, igual que seeder.py
    VALIDAR_REFERENCIAS_PG  "true" (por defecto) o "false"
"""
import os
import uuid
import warnings
from datetime import datetime, timezone
from typing import Any

import psycopg2
from bson import ObjectId
from bson.errors import InvalidId
from dotenv import load_dotenv
from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError, WriteError

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "urvalue")
VALIDAR_REFERENCIAS_PG = os.getenv("VALIDAR_REFERENCIAS_PG", "true").lower() == "true"

PG_CONFIG = {
    "dbname": os.getenv("DB_NAME", "UrValue_db"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
}

# ---------------------------------------------------------------------
# Autenticacion: aqui se conecta el login con JWT del Integrante 1.
# Cambien esta linea por la funcion que valida el token en su backend
# (debe levantar HTTPException 401 si no hay token valido).
# ---------------------------------------------------------------------
try:
    from backend.auth import get_current_user as exigir_usuario  # noqa: F401
    AUTH_CONECTADA = True
except ImportError:
    AUTH_CONECTADA = False

    def exigir_usuario():
        return None

    warnings.warn("mongo_api: no se encontro backend.auth.get_current_user, "
                  "los endpoints de Mongo estan SIN proteger.")

# ---------------------------------------------------------------------
# Reglas por coleccion
#   obligatorios: campos que deben venir
#   fechas:       campos que llegan como texto ISO 8601 y se guardan como Date
#   unico:        campo con indice unico (para dar un error claro)
# ---------------------------------------------------------------------
COLECCIONES = {
    "logs_auditoria": {"obligatorios": ["usuario_id", "accion", "fecha"], "fechas": ["fecha"]},
    "logs_acceso": {"obligatorios": ["usuario_id", "evento", "fecha"], "fechas": ["fecha"]},
    "reportes_contenido": {"obligatorios": ["usuario_id", "zona_id", "titulo", "fecha_creacion"],
                           "fechas": ["fecha_creacion"]},
    "caracteristicas": {"obligatorios": ["propiedad_id", "tipo", "atributos"],
                        "fechas": ["fecha_actualizacion"], "unico": "propiedad_id"},
    "resenas_propiedad": {"obligatorios": ["usuario_id", "propiedad_id", "calificacion", "fecha"],
                          "fechas": ["fecha"], "unico": "usuario_id y propiedad_id"},
    "historial_busquedas": {"obligatorios": ["usuario_id", "filtros", "fecha"], "fechas": ["fecha"]},
    "alertas": {"obligatorios": ["usuario_id", "tipo", "mensaje", "leida", "fecha"], "fechas": ["fecha"]},
}

# Campo de Mongo -> (tabla, columna) de PostgreSQL donde debe existir
REFERENCIAS_PG = {
    "usuario_id": ("usuarios", "usuario_id"),
    "zona_id": ("zonas", "zona_id"),
    "propiedad_id": ("propiedades", "propiedad_id"),
}

_cliente = None


def get_db():
    """Base de datos de Mongo (se crea una sola conexion y se reutiliza)."""
    global _cliente
    if _cliente is None:
        _cliente = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    return _cliente[MONGO_DB]


# ---------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------
def a_json(valor: Any) -> Any:
    """Convierte ObjectId y fechas a texto para poder responder en JSON."""
    if isinstance(valor, ObjectId):
        return str(valor)
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=timezone.utc)
        return valor.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    if isinstance(valor, dict):
        return {k: a_json(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [a_json(v) for v in valor]
    return valor


def obtener_coleccion(db, nombre: str):
    if nombre not in COLECCIONES:
        raise HTTPException(404, f"La colección '{nombre}' no existe. "
                                 f"Opciones: {', '.join(COLECCIONES)}")
    return db[nombre]


def a_object_id(doc_id: str) -> ObjectId:
    try:
        return ObjectId(doc_id)
    except (InvalidId, TypeError):
        raise HTTPException(404, "Documento no encontrado (id inválido)")


def preparar_documento(nombre: str, cuerpo: dict) -> dict:
    """Valida lo basico y convierte las fechas de texto ISO 8601 a Date."""
    regla = COLECCIONES[nombre]
    doc = {k: v for k, v in cuerpo.items() if k != "_id"}

    faltan = [c for c in regla["obligatorios"] if doc.get(c) in (None, "")]
    if faltan:
        raise HTTPException(422, f"Faltan campos obligatorios: {', '.join(faltan)}")

    for campo in regla["fechas"]:
        valor = doc.get(campo)
        if valor is None:
            continue
        if isinstance(valor, str):
            try:
                valor = datetime.fromisoformat(valor.replace("Z", "+00:00"))
            except ValueError:
                raise HTTPException(422, f"'{campo}' debe ser una fecha ISO 8601, "
                                         f"por ejemplo 2026-12-01T20:15:00Z")
            if valor.tzinfo is None:
                valor = valor.replace(tzinfo=timezone.utc)
            doc[campo] = valor
    return doc


def verificar_referencias(doc: dict):
    """Mongo no tiene llaves foraneas: aqui se comprueba que los ids
    usuario_id, zona_id y propiedad_id existan en PostgreSQL."""
    if not VALIDAR_REFERENCIAS_PG:
        return
    pendientes = {c: doc[c] for c in REFERENCIAS_PG if c in doc}
    if not pendientes:
        return
    try:
        conn = psycopg2.connect(connect_timeout=5, **PG_CONFIG)
    except psycopg2.Error:
        raise HTTPException(503, "No se pudo conectar a PostgreSQL para validar los ids. "
                                 "Revisa las variables DB_* o pon VALIDAR_REFERENCIAS_PG=false")
    try:
        cur = conn.cursor()
        for campo, valor in pendientes.items():
            tabla, columna = REFERENCIAS_PG[campo]
            if campo == "usuario_id":
                try:
                    uuid.UUID(str(valor))
                except ValueError:
                    raise HTTPException(422, "usuario_id debe ser un UUID")
            elif isinstance(valor, bool) or not isinstance(valor, int):
                raise HTTPException(422, f"{campo} debe ser un número entero")
            # tabla y columna salen de la constante de arriba, no del usuario
            cur.execute(f"SELECT 1 FROM {tabla} WHERE {columna} = %s", (valor,))
            if cur.fetchone() is None:
                raise HTTPException(422, f"{campo}={valor} no existe en PostgreSQL ({tabla})")
    finally:
        conn.close()


def error_de_mongo(nombre: str, e: PyMongoError):
    if isinstance(e, DuplicateKeyError):
        campo = COLECCIONES[nombre].get("unico", "el campo unico")
        raise HTTPException(409, f"Ya existe un documento con el mismo {campo}")
    if isinstance(e, WriteError) and e.code == 121:
        raise HTTPException(422, "El documento no cumple la validación ($jsonSchema) de la colección: "
                                 "revisa tipos y valores permitidos")
    raise HTTPException(500, f"Error de MongoDB: {e}")


# ---------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------
router = APIRouter(prefix="/api/mongo", tags=["MongoDB"], dependencies=[Depends(exigir_usuario)])


@router.get("/colecciones")
def listar_colecciones():
    return {"colecciones": list(COLECCIONES)}


@router.get("/{coleccion}")
def listar(coleccion: str, limit: int = Query(50, ge=1, le=200), skip: int = Query(0, ge=0),
           db=Depends(get_db)):
    col = obtener_coleccion(db, coleccion)
    try:
        total = col.count_documents({})
        items = list(col.find().sort("_id", -1).skip(skip).limit(limit))
    except PyMongoError as e:
        raise HTTPException(503, f"No se pudo leer de MongoDB: {e}")
    return {"total": total, "items": a_json(items)}


@router.get("/{coleccion}/{doc_id}")
def leer(coleccion: str, doc_id: str, db=Depends(get_db)):
    col = obtener_coleccion(db, coleccion)
    doc = col.find_one({"_id": a_object_id(doc_id)})
    if doc is None:
        raise HTTPException(404, "Documento no encontrado")
    return a_json(doc)


@router.post("/{coleccion}", status_code=201)
def crear(coleccion: str, cuerpo: dict = Body(...), db=Depends(get_db)):
    col = obtener_coleccion(db, coleccion)
    doc = preparar_documento(coleccion, cuerpo)
    verificar_referencias(doc)
    try:
        res = col.insert_one(doc)
    except PyMongoError as e:
        error_de_mongo(coleccion, e)
    return a_json(col.find_one({"_id": res.inserted_id}))


@router.put("/{coleccion}/{doc_id}")
def actualizar(coleccion: str, doc_id: str, cuerpo: dict = Body(...), db=Depends(get_db)):
    col = obtener_coleccion(db, coleccion)
    oid = a_object_id(doc_id)
    doc = preparar_documento(coleccion, cuerpo)
    verificar_referencias(doc)
    try:
        res = col.replace_one({"_id": oid}, doc)
    except PyMongoError as e:
        error_de_mongo(coleccion, e)
    if res.matched_count == 0:
        raise HTTPException(404, "Documento no encontrado")
    return a_json(col.find_one({"_id": oid}))


@router.delete("/{coleccion}/{doc_id}")
def eliminar(coleccion: str, doc_id: str, db=Depends(get_db)):
    col = obtener_coleccion(db, coleccion)
    res = col.delete_one({"_id": a_object_id(doc_id)})
    if res.deleted_count == 0:
        raise HTTPException(404, "Documento no encontrado")
    return {"eliminado": True, "id": doc_id}


# ---------------------------------------------------------------------
# App para probar este modulo solo. En el proyecto, el main del backend
# incluye el router y esto no se usa.
# ---------------------------------------------------------------------
app = FastAPI(title="UrValue - CRUD MongoDB")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)

_CARPETA_FRONTEND = os.path.join(os.path.dirname(__file__), "..", "frontend")


@app.get("/mongo", include_in_schema=False)
def pagina_mongo():
    return RedirectResponse("/frontend/mongo.html")


# Sirve mongo.html y estilos.css (la carpeta frontend)
app.mount("/frontend", StaticFiles(directory=_CARPETA_FRONTEND), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.mongo_api:app", host="127.0.0.1", port=8000, reload=True)
