import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException

load_dotenv()

router = APIRouter(prefix="/api/mercado", tags=["Inteligencia de Mercado"])

def get_pg():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "UrValue_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        cursor_factory=RealDictCursor
    )

@router.get("/zonas")
def obtener_ranking_zonas():
    conn = get_pg()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT
                zona_id::text,
                zona,
                municipio,
                tipo_zona,
                codigo_postal,
                COALESCE(score_general, 0)::float AS score_general,
                COALESCE(seguridad, 0)::float AS seguridad,
                COALESCE(plusvalia, 0)::float AS plusvalia,
                COALESCE(movilidad, 0)::float AS movilidad,
                COALESCE(servicios_publicos, 0)::float AS servicios_publicos,
                COALESCE(areas_verdes, 0)::float AS areas_verdes,
                COALESCE(promedio_indicadores, 0)::float AS promedio_indicadores,
                COALESCE(total_propiedades, 0)::int AS total_propiedades,
                COALESCE(precio_promedio, 0)::float AS precio_promedio,
                COALESCE(precio_m2_promedio, 0)::float AS precio_m2_promedio,
                COALESCE(escuelas, 0)::int AS escuelas,
                COALESCE(hospitales, 0)::int AS hospitales,
                COALESCE(parques, 0)::int AS parques,
                COALESCE(estaciones_transporte, 0)::int AS estaciones_transporte,
                COALESCE(ranking_general, 0)::int AS ranking_general
            FROM v_ranking_zonas
            ORDER BY ranking_general ASC, zona ASC;
        """)
        return cur.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al consultar ranking de zonas: {str(e)}")
    finally:
        cur.close()
        conn.close()

@router.get("/propiedades-detalle")
def obtener_propiedades_detalle():
    conn = get_pg()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT
                propiedad_id::text,
                titulo,
                COALESCE(precio, 0)::float AS precio,
                COALESCE(superficie_m2, 0)::float AS superficie_m2,
                COALESCE(precio_m2, 0)::float AS precio_m2,
                zona,
                tipo_zona,
                municipio,
                COALESCE(precio_promedio_zona, 0)::float AS precio_promedio_zona,
                COALESCE(diferencia_vs_zona_pct, 0)::float AS diferencia_vs_zona_pct,
                agente,
                inmobiliaria,
                COALESCE(total_favoritos, 0)::int AS total_favoritos
            FROM v_propiedades_detalle
            ORDER BY diferencia_vs_zona_pct ASC;
        """)
        return cur.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al consultar propiedades detalle: {str(e)}")
    finally:
        cur.close()
        conn.close()