"""
seed_mongo.py
Genera los datos sinteticos de las colecciones de MongoDB (con Faker),
los guarda en seeds.json y, si se pide, los importa a MongoDB.

Los ids de usuarios, zonas y propiedades se leen de PostgreSQL, asi que
hay que correr antes scripts/seeder.py (el de las 32 tablas).

Uso:
    python scripts/seed_mongo.py                 # solo genera seeds.json
    python scripts/seed_mongo.py --importar      # genera seeds.json e importa a Mongo
    python scripts/seed_mongo.py --solo-importar # importa el seeds.json que ya existe

Variables de entorno (.env): DB_* para PostgreSQL, igual que seeder.py, y
    MONGO_URI (por defecto mongodb://localhost:27017)
    MONGO_DB  (por defecto urvalue)
"""
import argparse
import os
import random
import sys
from datetime import timezone

import psycopg2
from bson import json_util
from dotenv import load_dotenv
from faker import Faker
from pymongo import MongoClient

load_dotenv()

fake = Faker("es_MX")

DB_CONFIG = {
    "dbname": os.getenv("DB_NAME", "UrValue_db"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
}
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "urvalue")

N_AUDITORIA = 300
N_ACCESO = 500
N_REPORTES = 120
N_RESENAS = 200
N_BUSQUEDAS = 250
N_ALERTAS = 300


def leer_ids_postgres():
    """Trae de PostgreSQL los ids que usan los documentos."""
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        cur = conn.cursor()
        cur.execute("SELECT usuario_id::text FROM usuarios")
        usuarios = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT zona_id FROM zonas")
        zonas = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT propiedad_id FROM propiedades")
        propiedades = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT codigo FROM indicadores")
        indicadores = [r[0] for r in cur.fetchall()]
    finally:
        conn.close()
    if not (usuarios and zonas and propiedades and indicadores):
        sys.exit("Faltan datos en PostgreSQL. Corre primero scripts/seeder.py")
    return usuarios, zonas, propiedades, indicadores


def fecha_reciente(dias):
    return fake.date_time_between(start_date=f"-{dias}d", end_date="now", tzinfo=timezone.utc)


def generar_auditoria(usuarios, zonas, propiedades):
    acciones = [
        ("CREAR_PROPIEDAD", "propiedades", propiedades),
        ("ACTUALIZAR_PROPIEDAD", "propiedades", propiedades),
        ("ELIMINAR_PROPIEDAD", "propiedades", propiedades),
        ("UPDATE_ZONA", "zonas", zonas),
        ("CREAR_FAVORITO", "favoritos", propiedades),
        ("GENERAR_REPORTE", "zonas", zonas),
    ]
    docs = []
    for _ in range(N_AUDITORIA):
        accion, entidad, ids = random.choice(acciones)
        detalle = {}
        if accion.startswith("ACTUALIZAR") or accion.startswith("UPDATE"):
            detalle = {"campo": random.choice(["precio", "titulo", "tipo_zona"]),
                       "antes": str(random.randint(1, 500)),
                       "despues": str(random.randint(1, 500))}
        elif accion.startswith("CREAR"):
            detalle = {"origen": random.choice(["web", "api", "importacion"])}
        docs.append({
            "usuario_id": random.choice(usuarios),
            "accion": accion,
            "entidad": entidad,
            "entidad_id": random.choice(ids),
            "detalle": detalle,
            "ip": fake.ipv4(),
            "fecha": fecha_reciente(90),
        })
    return docs


def generar_acceso(usuarios):
    # Las fechas van dentro de los ultimos 25 dias para que el indice TTL
    # (30 dias) no las borre en cuanto se importen.
    eventos = ["login_ok"] * 7 + ["login_fallido"] * 2 + ["logout"]
    return [{
        "usuario_id": random.choice(usuarios),
        "evento": random.choice(eventos),
        "ip": fake.ipv4(),
        "user_agent": fake.user_agent()[:300],
        "fecha": fecha_reciente(25),
    } for _ in range(N_ACCESO)]


def generar_reportes(usuarios, zonas, indicadores):
    docs = []
    for _ in range(N_REPORTES):
        zona = random.choice(zonas)
        docs.append({
            "usuario_id": random.choice(usuarios),
            "zona_id": zona,
            "titulo": f"Reporte de la zona {zona}: {fake.catch_phrase()}"[:255],
            "secciones": [
                {"titulo": "Resumen", "contenido": fake.paragraph(nb_sentences=3)},
                {"titulo": "Recomendación", "contenido": fake.paragraph(nb_sentences=2)},
            ],
            "indicadores": [
                {"codigo": c, "valor": round(random.uniform(1, 10), 2)}
                for c in random.sample(indicadores, k=min(3, len(indicadores)))
            ],
            "fecha_creacion": fecha_reciente(180),
        })
    return docs


def generar_caracteristicas(propiedades):
    docs = []
    for p_id in propiedades:  # una por propiedad (hay indice unico)
        tipo = random.choice(["casa", "departamento", "terreno", "local"])
        if tipo == "casa":
            atributos = {"recamaras": random.randint(1, 5), "banos": random.randint(1, 4),
                         "jardin": random.choice([True, False]),
                         "estacionamientos": random.randint(0, 3)}
        elif tipo == "departamento":
            atributos = {"recamaras": random.randint(1, 3), "piso": random.randint(1, 20),
                         "elevador": random.choice([True, False]),
                         "amenidades": random.sample(["alberca", "gimnasio", "roof garden", "vigilancia"], k=2)}
        elif tipo == "terreno":
            atributos = {"uso_suelo": random.choice(["habitacional", "comercial", "mixto"]),
                         "frente_m": random.randint(6, 40), "servicios": random.choice([True, False])}
        else:
            atributos = {"giro": random.choice(["restaurante", "oficina", "tienda"]),
                         "bodega": random.choice([True, False])}
        docs.append({
            "propiedad_id": p_id,
            "tipo": tipo,
            "atributos": atributos,
            "etiquetas": random.sample(["nuevo", "remodelado", "cerca del metro", "seguro", "plusvalía"],
                                       k=random.randint(1, 3)),
            "fecha_actualizacion": fecha_reciente(60),
        })
    return docs


def generar_resenas(usuarios, propiedades):
    docs = []
    usados = set()  # un usuario solo reseña una vez cada propiedad (indice unico)
    maximo = min(N_RESENAS, len(usuarios) * len(propiedades))
    while len(docs) < maximo:
        par = (random.choice(usuarios), random.choice(propiedades))
        if par in usados:
            continue
        usados.add(par)
        respuestas = [{"usuario_id": random.choice(usuarios), "texto": fake.sentence(nb_words=8)}
                      for _ in range(random.randint(0, 2))]
        docs.append({
            "usuario_id": par[0],
            "propiedad_id": par[1],
            "calificacion": random.randint(1, 5),
            "comentario": fake.paragraph(nb_sentences=2),
            "etiquetas": random.sample(["buena ubicación", "ruidoso", "seguro", "precio justo", "bien conservado"],
                                       k=random.randint(0, 3)),
            "respuestas": respuestas,
            "fecha": fecha_reciente(180),
        })
    return docs


def generar_busquedas(usuarios, zonas):
    municipios = ["Guadalajara", "Zapopan", "Tlaquepaque", "Tonalá", "Tlajomulco de Zúñiga"]
    docs = []
    for _ in range(N_BUSQUEDAS):
        filtros = {}
        # cada busqueda usa filtros distintos
        if random.random() < 0.6:
            filtros["municipio"] = random.choice(municipios)
        if random.random() < 0.5:
            filtros["tipo"] = random.choice(["casa", "departamento", "terreno", "local"])
        if random.random() < 0.5:
            minimo = random.randint(5, 40) * 100000
            filtros["precio_min"] = minimo
            filtros["precio_max"] = minimo + random.randint(5, 30) * 100000
        if random.random() < 0.3:
            filtros["recamaras_min"] = random.randint(1, 4)
        if random.random() < 0.3:
            filtros["zona_id"] = random.choice(zonas)
        docs.append({
            "usuario_id": random.choice(usuarios),
            "filtros": filtros,
            "resultados": random.randint(0, 60),
            "fecha": fecha_reciente(90),
        })
    return docs


def generar_alertas(usuarios, zonas, propiedades):
    docs = []
    for _ in range(N_ALERTAS):
        tipo = random.choice(["zona_nueva", "bajada_precio", "pago", "sistema"])
        if tipo == "zona_nueva":
            zona = random.choice(zonas)
            mensaje, datos = f"Se agregaron datos nuevos de la zona {zona}", {"zona_id": zona}
        elif tipo == "bajada_precio":
            prop = random.choice(propiedades)
            mensaje = f"Bajó el precio de la propiedad {prop}"
            datos = {"propiedad_id": prop, "descuento_pct": random.randint(1, 15)}
        elif tipo == "pago":
            mensaje = "Tu pago se registró correctamente"
            datos = {"monto": round(random.uniform(100, 1500), 2)}
        else:
            mensaje, datos = "Actualizamos los indicadores de la plataforma", {}
        docs.append({
            "usuario_id": random.choice(usuarios),
            "tipo": tipo,
            "mensaje": mensaje,
            "datos": datos,
            "leida": random.choice([True, False]),
            "fecha": fecha_reciente(60),
        })
    return docs


def guardar_json(datos, ruta):
    # Extended JSON: las fechas quedan como {"$date": "2026-12-01T20:15:00Z"} (ISO 8601)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(json_util.dumps(datos, indent=2, ensure_ascii=False))
    total = sum(len(v) for v in datos.values())
    print(f"{ruta} generado: {total} documentos ({', '.join(f'{k}: {len(v)}' for k, v in datos.items())})")


def importar_a_mongo(ruta):
    with open(ruta, encoding="utf-8") as f:
        datos = json_util.loads(f.read())
    cliente = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = cliente[MONGO_DB]
    for nombre, docs in datos.items():
        db[nombre].delete_many({})  # se puede repetir sin duplicar
        db[nombre].insert_many(docs)
        print(f"  {nombre}: {db[nombre].count_documents({})} documentos importados")
    cliente.close()


def main():
    ap = argparse.ArgumentParser(description="Datos sinteticos para MongoDB")
    ap.add_argument("--importar", action="store_true", help="generar seeds.json e importarlo a MongoDB")
    ap.add_argument("--solo-importar", action="store_true", help="importar el seeds.json existente")
    ap.add_argument("--salida", default="seeds.json", help="archivo de salida (por defecto seeds.json)")
    args = ap.parse_args()

    if not args.solo_importar:
        print("Leyendo ids de PostgreSQL...")
        usuarios, zonas, propiedades, indicadores = leer_ids_postgres()
        datos = {
            "logs_auditoria": generar_auditoria(usuarios, zonas, propiedades),
            "logs_acceso": generar_acceso(usuarios),
            "reportes_contenido": generar_reportes(usuarios, zonas, indicadores),
            "caracteristicas": generar_caracteristicas(propiedades),
            "resenas_propiedad": generar_resenas(usuarios, propiedades),
            "historial_busquedas": generar_busquedas(usuarios, zonas),
            "alertas": generar_alertas(usuarios, zonas, propiedades),
        }
        guardar_json(datos, args.salida)

    if args.importar or args.solo_importar:
        print(f"Importando a MongoDB ({MONGO_URI}, base {MONGO_DB})...")
        importar_a_mongo(args.salida)
        print("Listo.")


if __name__ == "__main__":
    main()
