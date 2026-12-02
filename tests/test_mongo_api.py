"""
Pruebas del CRUD de MongoDB (para la seccion 7 del reporte).
Usan mongomock (MongoDB simulado en memoria) y el PostgreSQL real del
proyecto para comprobar que los ids existan.

    pip install pytest httpx mongomock
    pytest tests/ -v
"""
import json
import os
import sys

import mongomock
import psycopg2
import pytest
from bson import json_util
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import mongo_api  # noqa: E402

BASE = mongomock.MongoClient()["urvalue_test"]


@pytest.fixture(autouse=True)
def base_limpia():
    for nombre in mongo_api.COLECCIONES:
        BASE[nombre].drop()
    BASE["caracteristicas"].create_index("propiedad_id", unique=True)
    BASE["resenas_propiedad"].create_index([("usuario_id", 1), ("propiedad_id", 1)], unique=True)
    mongo_api.app.dependency_overrides[mongo_api.get_db] = lambda: BASE
    yield
    mongo_api.app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def ids_pg():
    conn = psycopg2.connect(**mongo_api.PG_CONFIG)
    cur = conn.cursor()
    cur.execute("SELECT usuario_id::text FROM usuarios LIMIT 1")
    u = cur.fetchone()[0]
    cur.execute("SELECT zona_id FROM zonas LIMIT 1")
    z = cur.fetchone()[0]
    cur.execute("SELECT propiedad_id FROM propiedades LIMIT 1")
    p = cur.fetchone()[0]
    conn.close()
    return u, z, p


cliente = TestClient(mongo_api.app)


def auditoria(u, **extra):
    d = {"usuario_id": u, "accion": "CREAR_PROPIEDAD", "entidad": "propiedades",
         "entidad_id": 1, "detalle": {"origen": "web"}, "fecha": "2026-12-01T20:15:00Z"}
    d.update(extra)
    return d


def test_lista_colecciones():
    r = cliente.get("/api/mongo/colecciones")
    assert r.status_code == 200
    assert set(r.json()["colecciones"]) == {"logs_auditoria", "logs_acceso", "reportes_contenido",
                                            "caracteristicas", "resenas_propiedad",
                                            "historial_busquedas", "alertas"}


def test_crud_completo(ids_pg):
    u, _, _ = ids_pg
    # crear
    r = cliente.post("/api/mongo/logs_auditoria", json=auditoria(u))
    assert r.status_code == 201
    doc = r.json()
    assert doc["fecha"] == "2026-12-01T20:15:00.000Z"          # ISO 8601
    assert isinstance(BASE["logs_auditoria"].find_one()["fecha"], __import__("datetime").datetime)  # Date en Mongo
    _id = doc["_id"]
    # leer
    assert cliente.get(f"/api/mongo/logs_auditoria/{_id}").json()["accion"] == "CREAR_PROPIEDAD"
    lista = cliente.get("/api/mongo/logs_auditoria").json()
    assert lista["total"] == 1 and len(lista["items"]) == 1
    # actualizar
    r = cliente.put(f"/api/mongo/logs_auditoria/{_id}", json=auditoria(u, accion="ACTUALIZAR_PROPIEDAD"))
    assert r.status_code == 200 and r.json()["accion"] == "ACTUALIZAR_PROPIEDAD"
    # eliminar
    assert cliente.delete(f"/api/mongo/logs_auditoria/{_id}").json()["eliminado"] is True
    assert cliente.get(f"/api/mongo/logs_auditoria/{_id}").status_code == 404
    assert cliente.get("/api/mongo/logs_auditoria").json()["total"] == 0


def test_usuario_que_no_existe_en_postgres():
    r = cliente.post("/api/mongo/logs_auditoria", json=auditoria("00000000-0000-0000-0000-000000000000"))
    assert r.status_code == 422 and "no existe en PostgreSQL" in r.json()["detail"]


def test_usuario_id_no_es_uuid():
    r = cliente.post("/api/mongo/logs_auditoria", json=auditoria("hola"))
    assert r.status_code == 422 and "UUID" in r.json()["detail"]


def test_faltan_campos(ids_pg):
    r = cliente.post("/api/mongo/logs_auditoria", json={"usuario_id": ids_pg[0]})
    assert r.status_code == 422 and "accion" in r.json()["detail"]


def test_fecha_invalida(ids_pg):
    r = cliente.post("/api/mongo/logs_auditoria", json=auditoria(ids_pg[0], fecha="ayer"))
    assert r.status_code == 422 and "ISO 8601" in r.json()["detail"]


def test_zona_id_debe_ser_numero(ids_pg):
    u, _, _ = ids_pg
    r = cliente.post("/api/mongo/reportes_contenido", json={
        "usuario_id": u, "zona_id": "uno", "titulo": "Reporte", "fecha_creacion": "2026-12-01T00:00:00Z"})
    assert r.status_code == 422 and "entero" in r.json()["detail"]


def test_reporte_con_zona_valida(ids_pg):
    u, z, _ = ids_pg
    r = cliente.post("/api/mongo/reportes_contenido", json={
        "usuario_id": u, "zona_id": z, "titulo": "Reporte de prueba",
        "secciones": [{"titulo": "Resumen", "contenido": "texto"}],
        "indicadores": [{"codigo": "SEG_01", "valor": 8.5}],
        "fecha_creacion": "2026-12-01T00:00:00Z"})
    assert r.status_code == 201 and r.json()["indicadores"][0]["valor"] == 8.5


def test_caracteristicas_propiedad_duplicada(ids_pg):
    _, _, p = ids_pg
    cuerpo = {"propiedad_id": p, "tipo": "casa", "atributos": {"jardin": True}}
    assert cliente.post("/api/mongo/caracteristicas", json=cuerpo).status_code == 201
    r = cliente.post("/api/mongo/caracteristicas", json=cuerpo)
    assert r.status_code == 409 and "propiedad_id" in r.json()["detail"]


def test_resena_con_respuestas_y_duplicada(ids_pg):
    u, _, p = ids_pg
    cuerpo = {"usuario_id": u, "propiedad_id": p, "calificacion": 4, "comentario": "Buena zona",
              "respuestas": [{"usuario_id": u, "texto": "Gracias"}], "fecha": "2026-12-01T10:00:00Z"}
    r = cliente.post("/api/mongo/resenas_propiedad", json=cuerpo)
    assert r.status_code == 201 and r.json()["respuestas"][0]["texto"] == "Gracias"
    r = cliente.post("/api/mongo/resenas_propiedad", json=cuerpo)
    assert r.status_code == 409 and "usuario_id y propiedad_id" in r.json()["detail"]


def test_busqueda_con_filtros_variables(ids_pg):
    u = ids_pg[0]
    for filtros in ({"municipio": "Zapopan"}, {"tipo": "casa", "precio_max": 2000000}):
        r = cliente.post("/api/mongo/historial_busquedas",
                         json={"usuario_id": u, "filtros": filtros, "fecha": "2026-12-01T10:00:00Z"})
        assert r.status_code == 201 and r.json()["filtros"] == filtros


def test_alerta_con_leida_falso(ids_pg):
    u = ids_pg[0]
    r = cliente.post("/api/mongo/alertas", json={"usuario_id": u, "tipo": "pago", "mensaje": "Pago registrado",
                                                 "datos": {"monto": 299.0}, "leida": False,
                                                 "fecha": "2026-12-01T10:00:00Z"})
    assert r.status_code == 201 and r.json()["leida"] is False


def test_coleccion_desconocida_e_id_invalido():
    assert cliente.get("/api/mongo/usuarios").status_code == 404
    assert cliente.get("/api/mongo/logs_acceso/abc").status_code == 404
    assert cliente.delete("/api/mongo/logs_acceso/64b7f0a1c2d3e4f5a6b7c8d9").status_code == 404


def test_seeds_json_se_importa_bien():
    ruta = os.path.join(os.path.dirname(__file__), "..", "seeds.json")
    if not os.path.exists(ruta):
        pytest.skip("no existe seeds.json")
    datos = json_util.loads(open(ruta, encoding="utf-8").read())
    for nombre, docs in datos.items():
        BASE[nombre].insert_many(docs)
        assert BASE[nombre].count_documents({}) == len(docs) > 0
    una = BASE["logs_acceso"].find_one()
    assert isinstance(una["fecha"], __import__("datetime").datetime)
