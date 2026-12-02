"""
CRUD de PostgreSQL (Integrante 2)

Endpoints REST para operar en vivo las tablas de PostgreSQL desde frontend/sql.html:

    /api/sql/catalogos            listas para los <select> de los formularios
    /api/sql/propiedades          CRUD completo (GET, POST, PUT, DELETE)
    /api/sql/pagos                CRUD completo
    /api/sql/historial-pagos      tabla protegida por trigger (solo insercion)
    /api/sql/auditoria            tabla protegida por trigger (solo insercion)

Los triggers trg_historial_pagos_solo_insercion y trg_auditoria_solo_insercion
(scripts/schema.sql) dejan insertar, pero rechazan cualquier UPDATE o DELETE.
Cuando eso pasa, este modulo responde 409 con origen = "trigger" para que la
pantalla muestre el mensaje que lanzo PostgreSQL.

Conexion: usa las mismas variables DB_* de .env.example.
"""

import os
import warnings
from typing import Optional
from uuid import UUID

import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

PG_CONFIG = {
    "dbname": os.getenv("DB_NAME", "UrValue_db"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
}

# ---------------------------------------------------------------------
# Autenticacion
# Cuando el Integrante 1 cree backend/auth.py con get_current_user,
# los endpoints quedan protegidos con JWT sin cambiar nada aqui.
# ---------------------------------------------------------------------
try:
    from backend.auth import get_current_user as exigir_usuario  # noqa: F401
except ImportError:
    def exigir_usuario():
        return None
    warnings.warn("sql_crud: no se encontro backend.auth.get_current_user, "
                  "los endpoints de /api/sql quedan sin proteccion JWT")


# ---------------------------------------------------------------------
# Conexion y manejo de errores
# ---------------------------------------------------------------------
def traducir_error(e: psycopg2.Error):
    """Convierte un error de PostgreSQL en una respuesta HTTP entendible."""
    codigo = e.pgcode or ""
    mensaje = (e.diag.message_primary if e.diag else None) or str(e).strip()

    if codigo == "P0001":   # RAISE EXCEPTION dentro de una funcion de trigger
        raise HTTPException(409, {"origen": "trigger", "mensaje": mensaje})
    if codigo == "23514":   # CHECK
        raise HTTPException(422, {"origen": "check", "mensaje": f"No cumple una regla de la tabla: {mensaje}"})
    if codigo == "23503":   # llave foranea
        raise HTTPException(409, {"origen": "llave_foranea", "mensaje": mensaje})
    if codigo == "23505":   # UNIQUE
        raise HTTPException(409, {"origen": "unico", "mensaje": mensaje})
    if codigo.startswith("22"):  # dato con formato invalido
        raise HTTPException(422, {"origen": "dato", "mensaje": mensaje})
    raise HTTPException(500, {"origen": "postgres", "mensaje": mensaje})


def ejecutar(sql: str, params: tuple = (), modo: str = "todos"):
    """Ejecuta una consulta en su propia transaccion.
    modo: "todos" -> lista de filas, "uno" -> una fila o None, "nada" -> filas afectadas."""
    try:
        conn = psycopg2.connect(connect_timeout=5, **PG_CONFIG)
    except psycopg2.OperationalError:
        raise HTTPException(503, {"origen": "conexion",
                                  "mensaje": "No se pudo conectar a PostgreSQL. Revisa las variables DB_* del .env"})
    try:
        with conn:  # COMMIT si todo sale bien, ROLLBACK si hay error
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, params)
                if modo == "uno":
                    return cur.fetchone()
                if modo == "nada":
                    return cur.rowcount
                return cur.fetchall()
    except psycopg2.Error as e:
        traducir_error(e)
    finally:
        conn.close()


def no_encontrado(fila, entidad: str, id_):
    if fila is None:
        raise HTTPException(404, {"origen": "api", "mensaje": f"{entidad} {id_} no existe"})
    return fila


router = APIRouter(prefix="/api/sql", tags=["PostgreSQL CRUD"], dependencies=[Depends(exigir_usuario)])


# ---------------------------------------------------------------------
# Catalogos para los formularios
# ---------------------------------------------------------------------
@router.get("/catalogos")
def catalogos():
    return {
        "agentes": ejecutar("""
            SELECT a.agente_id AS id, u.nombre || ' ' || u.apellido || ' (' || i.nombre_comercial || ')' AS texto
            FROM agentes a
            JOIN usuarios u ON u.usuario_id = a.usuario_id
            JOIN inmobiliarias i ON i.inmobiliaria_id = a.inmobiliaria_id
            ORDER BY texto"""),
        "zonas": ejecutar("""
            SELECT z.zona_id AS id, z.nombre || ' - ' || m.nombre AS texto
            FROM zonas z JOIN municipios m ON m.municipio_id = z.municipio_id
            ORDER BY texto"""),
        "suscripciones": ejecutar("""
            SELECT s.suscripcion_id AS id,
                   '#' || s.suscripcion_id || ' ' || u.email || ' - ' || p.nombre || ' (' || s.estado || ')' AS texto
            FROM suscripciones s
            JOIN usuarios u ON u.usuario_id = s.usuario_id
            JOIN planes p ON p.plan_id = s.plan_id
            ORDER BY s.suscripcion_id DESC"""),
        # Solo pagos que todavia no tienen factura (pago_id es UNIQUE en historial_pagos)
        "pagos_sin_factura": ejecutar("""
            SELECT p.pago_id AS id, '#' || p.pago_id || ' - $' || p.monto AS texto
            FROM pagos p
            WHERE NOT EXISTS (SELECT 1 FROM historial_pagos h WHERE h.pago_id = p.pago_id)
            ORDER BY p.pago_id DESC"""),
        "usuarios": ejecutar("""
            SELECT usuario_id::text AS id, nombre || ' ' || apellido || ' <' || email || '>' AS texto
            FROM usuarios ORDER BY nombre, apellido LIMIT 500"""),
    }


# ---------------------------------------------------------------------
# PROPIEDADES
# ---------------------------------------------------------------------
class PropiedadIn(BaseModel):
    agente_id: int
    zona_id: int
    titulo: str = Field(..., min_length=1, max_length=255)
    precio: float
    superficie_m2: Optional[float] = None


SELECT_PROPIEDADES = """
    SELECT pr.propiedad_id, pr.titulo, pr.precio, pr.superficie_m2,
           pr.agente_id, u.nombre || ' ' || u.apellido AS agente,
           pr.zona_id, z.nombre AS zona, m.nombre AS municipio
    FROM propiedades pr
    JOIN agentes a    ON a.agente_id = pr.agente_id
    JOIN usuarios u   ON u.usuario_id = a.usuario_id
    JOIN zonas z      ON z.zona_id = pr.zona_id
    JOIN municipios m ON m.municipio_id = z.municipio_id
"""


@router.get("/propiedades")
def listar_propiedades(buscar: str = "", limite: int = Query(50, ge=1, le=500), desde: int = Query(0, ge=0)):
    filas = ejecutar(SELECT_PROPIEDADES + """
        WHERE pr.titulo ILIKE %s OR z.nombre ILIKE %s
        ORDER BY pr.propiedad_id DESC LIMIT %s OFFSET %s""",
        (f"%{buscar}%", f"%{buscar}%", limite, desde))
    total = ejecutar("""SELECT COUNT(*) AS n FROM propiedades pr JOIN zonas z ON z.zona_id = pr.zona_id
                        WHERE pr.titulo ILIKE %s OR z.nombre ILIKE %s""",
                     (f"%{buscar}%", f"%{buscar}%"), "uno")["n"]
    return {"total": total, "datos": filas}


@router.get("/propiedades/{propiedad_id}")
def leer_propiedad(propiedad_id: int):
    fila = ejecutar(SELECT_PROPIEDADES + " WHERE pr.propiedad_id = %s", (propiedad_id,), "uno")
    return no_encontrado(fila, "La propiedad", propiedad_id)


@router.post("/propiedades", status_code=201)
def crear_propiedad(d: PropiedadIn):
    return ejecutar("""
        INSERT INTO propiedades (agente_id, zona_id, titulo, precio, superficie_m2)
        VALUES (%s, %s, %s, %s, %s) RETURNING *""",
        (d.agente_id, d.zona_id, d.titulo.strip(), d.precio, d.superficie_m2), "uno")


@router.put("/propiedades/{propiedad_id}")
def actualizar_propiedad(propiedad_id: int, d: PropiedadIn):
    fila = ejecutar("""
        UPDATE propiedades
        SET agente_id = %s, zona_id = %s, titulo = %s, precio = %s, superficie_m2 = %s
        WHERE propiedad_id = %s RETURNING *""",
        (d.agente_id, d.zona_id, d.titulo.strip(), d.precio, d.superficie_m2, propiedad_id), "uno")
    return no_encontrado(fila, "La propiedad", propiedad_id)


@router.delete("/propiedades/{propiedad_id}")
def eliminar_propiedad(propiedad_id: int):
    # contactos y favoritos se borran solos (ON DELETE CASCADE)
    fila = ejecutar("DELETE FROM propiedades WHERE propiedad_id = %s RETURNING propiedad_id",
                    (propiedad_id,), "uno")
    no_encontrado(fila, "La propiedad", propiedad_id)
    return {"mensaje": f"Propiedad {propiedad_id} eliminada"}


# ---------------------------------------------------------------------
# PAGOS
# ---------------------------------------------------------------------
class PagoIn(BaseModel):
    suscripcion_id: int
    monto: float


SELECT_PAGOS = """
    SELECT p.pago_id, p.suscripcion_id, u.email AS usuario, pl.nombre AS plan,
           p.monto, p.fecha_creacion,
           EXISTS (SELECT 1 FROM historial_pagos h WHERE h.pago_id = p.pago_id) AS facturado
    FROM pagos p
    JOIN suscripciones s ON s.suscripcion_id = p.suscripcion_id
    JOIN usuarios u      ON u.usuario_id = s.usuario_id
    JOIN planes pl       ON pl.plan_id = s.plan_id
"""


@router.get("/pagos")
def listar_pagos(limite: int = Query(50, ge=1, le=500), desde: int = Query(0, ge=0)):
    filas = ejecutar(SELECT_PAGOS + " ORDER BY p.pago_id DESC LIMIT %s OFFSET %s", (limite, desde))
    total = ejecutar("SELECT COUNT(*) AS n FROM pagos", (), "uno")["n"]
    return {"total": total, "datos": filas}


@router.get("/pagos/{pago_id}")
def leer_pago(pago_id: int):
    return no_encontrado(ejecutar(SELECT_PAGOS + " WHERE p.pago_id = %s", (pago_id,), "uno"), "El pago", pago_id)


@router.post("/pagos", status_code=201)
def crear_pago(d: PagoIn):
    return ejecutar("INSERT INTO pagos (suscripcion_id, monto) VALUES (%s, %s) RETURNING *",
                    (d.suscripcion_id, d.monto), "uno")


@router.put("/pagos/{pago_id}")
def actualizar_pago(pago_id: int, d: PagoIn):
    fila = ejecutar("UPDATE pagos SET suscripcion_id = %s, monto = %s WHERE pago_id = %s RETURNING *",
                    (d.suscripcion_id, d.monto, pago_id), "uno")
    return no_encontrado(fila, "El pago", pago_id)


@router.delete("/pagos/{pago_id}")
def eliminar_pago(pago_id: int):
    # Si el pago ya tiene factura en historial_pagos, la llave foranea (RESTRICT) lo impide -> 409
    fila = ejecutar("DELETE FROM pagos WHERE pago_id = %s RETURNING pago_id", (pago_id,), "uno")
    no_encontrado(fila, "El pago", pago_id)
    return {"mensaje": f"Pago {pago_id} eliminado"}


# ---------------------------------------------------------------------
# HISTORIAL DE PAGOS  (trigger: solo insercion)
# ---------------------------------------------------------------------
class HistorialPagoIn(BaseModel):
    pago_id: int
    factura_url: Optional[str] = Field(None, max_length=500)


SELECT_HISTORIAL = """
    SELECT h.historial_pago_id, h.pago_id, p.monto, h.factura_url, p.fecha_creacion AS fecha_pago
    FROM historial_pagos h JOIN pagos p ON p.pago_id = h.pago_id
"""


@router.get("/historial-pagos")
def listar_historial(limite: int = Query(50, ge=1, le=500), desde: int = Query(0, ge=0)):
    filas = ejecutar(SELECT_HISTORIAL + " ORDER BY h.historial_pago_id DESC LIMIT %s OFFSET %s", (limite, desde))
    total = ejecutar("SELECT COUNT(*) AS n FROM historial_pagos", (), "uno")["n"]
    return {"total": total, "datos": filas}


@router.post("/historial-pagos", status_code=201)
def crear_historial(d: HistorialPagoIn):
    return ejecutar("INSERT INTO historial_pagos (pago_id, factura_url) VALUES (%s, %s) RETURNING *",
                    (d.pago_id, d.factura_url), "uno")


@router.put("/historial-pagos/{historial_pago_id}")
def actualizar_historial(historial_pago_id: int, d: HistorialPagoIn):
    # El trigger trg_historial_pagos_solo_insercion lo rechaza -> 409 origen "trigger"
    fila = ejecutar("UPDATE historial_pagos SET pago_id = %s, factura_url = %s "
                    "WHERE historial_pago_id = %s RETURNING *",
                    (d.pago_id, d.factura_url, historial_pago_id), "uno")
    return no_encontrado(fila, "El registro de historial", historial_pago_id)


@router.delete("/historial-pagos/{historial_pago_id}")
def eliminar_historial(historial_pago_id: int):
    fila = ejecutar("DELETE FROM historial_pagos WHERE historial_pago_id = %s RETURNING historial_pago_id",
                    (historial_pago_id,), "uno")
    no_encontrado(fila, "El registro de historial", historial_pago_id)
    return {"mensaje": f"Registro {historial_pago_id} eliminado"}


# ---------------------------------------------------------------------
# AUDITORIA  (trigger: solo insercion)
# ---------------------------------------------------------------------
class AuditoriaIn(BaseModel):
    usuario_id: UUID
    accion: str = Field(..., min_length=1, max_length=100)


SELECT_AUDITORIA = """
    SELECT e.evento_id, e.usuario_id, u.email AS usuario, e.accion, e.fecha_creacion
    FROM eventos_auditoria e JOIN usuarios u ON u.usuario_id = e.usuario_id
"""


@router.get("/auditoria")
def listar_auditoria(limite: int = Query(50, ge=1, le=500), desde: int = Query(0, ge=0)):
    filas = ejecutar(SELECT_AUDITORIA + " ORDER BY e.evento_id DESC LIMIT %s OFFSET %s", (limite, desde))
    total = ejecutar("SELECT COUNT(*) AS n FROM eventos_auditoria", (), "uno")["n"]
    return {"total": total, "datos": filas}


@router.post("/auditoria", status_code=201)
def crear_evento(d: AuditoriaIn):
    return ejecutar("INSERT INTO eventos_auditoria (usuario_id, accion) VALUES (%s, %s) RETURNING *",
                    (str(d.usuario_id), d.accion.strip()), "uno")


@router.put("/auditoria/{evento_id}")
def actualizar_evento(evento_id: int, d: AuditoriaIn):
    # El trigger trg_auditoria_solo_insercion lo rechaza -> 409 origen "trigger"
    fila = ejecutar("UPDATE eventos_auditoria SET usuario_id = %s, accion = %s WHERE evento_id = %s RETURNING *",
                    (str(d.usuario_id), d.accion.strip(), evento_id), "uno")
    return no_encontrado(fila, "El evento", evento_id)


@router.delete("/auditoria/{evento_id}")
def eliminar_evento(evento_id: int):
    fila = ejecutar("DELETE FROM eventos_auditoria WHERE evento_id = %s RETURNING evento_id", (evento_id,), "uno")
    no_encontrado(fila, "El evento", evento_id)
    return {"mensaje": f"Evento {evento_id} eliminado"}
