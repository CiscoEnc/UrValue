from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/suscripciones", tags=["Suscripciones ZMG"])

PLANES_ZMG = [
    {
        "id": "plan-esencial-zmg",
        "nombre": "ZMG Esencial",
        "precio_mensual": 299,
        "descripcion": "Consultas urbanas base y reportes esenciales para zonas de la ZMG.",
        "beneficios": [
            "Acceso a indicadores urbanos base de la ZMG",
            "Hasta 15 consultas de zona al mes",
            "Exportación básica de resúmenes",
        ],
    },
    {
        "id": "plan-pro-zmg",
        "nombre": "ZMG Analítica Pro",
        "precio_mensual": 799,
        "descripcion": "Análisis comparativo por colonia/municipio, alertas y reportes detallados.",
        "beneficios": [
            "Todo lo incluido en ZMG Esencial",
            "Consultas ilimitadas y comparativas entre zonas",
            "Alertas y reportes documentales avanzados",
        ],
    },
    {
        "id": "plan-institucional-zmg",
        "nombre": "ZMG Institucional / Equipo",
        "precio_mensual": 1999,
        "descripcion": "Diseñado para equipos, despachos y análisis multi-zona en toda la ZMG.",
        "beneficios": [
            "Todo lo incluido en ZMG Analítica Pro",
            "Múltiples asientos para equipo de trabajo",
            "Soporte prioritario y trazabilidad ampliada",
        ],
    },
]


class SuscripcionCreate(BaseModel):
    plan_id: str = Field(..., min_length=1)
    periodicidad: Literal["mensual", "anual"] = "mensual"
    zona_zmg: str = Field(..., min_length=1)
    notas: Optional[str] = ""


def _extraer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Falta el encabezado Authorization")
    partes = authorization.strip().split(" ", 1)
    if len(partes) != 2 or partes[0].lower() != "bearer" or not partes[1].strip():
        raise HTTPException(status_code=401, detail="Formato de token inválido (se espera Bearer <token>)")
    return partes[1].strip()


def _calcular_total(precio_mensual: float, periodicidad: str) -> float:
    if periodicidad == "anual":
        return round(precio_mensual * 12 * 0.85, 2)
    return round(precio_mensual, 2)


@router.get("/planes")
def obtener_planes():
    return {"planes": PLANES_ZMG, "descuento_anual": 0.15}


@router.post("", status_code=201)
def crear_suscripcion(
    datos: SuscripcionCreate,
    authorization: Optional[str] = Header(default=None),
):
    token = _extraer_token(authorization)

    plan = next((p for p in PLANES_ZMG if p["id"] == datos.plan_id), None)
    if not plan:
        raise HTTPException(status_code=404, detail=f"El plan '{datos.plan_id}' no existe")

    total = _calcular_total(plan["precio_mensual"], datos.periodicidad)
    ahora = datetime.now(timezone.utc).isoformat()

    return {
        "mensaje": "Suscripción registrada en modo simulación (pendiente de persistencia en BD)",
        "suscripcion": {
            "plan_id": plan["id"],
            "plan_nombre": plan["nombre"],
            "periodicidad": datos.periodicidad,
            "zona_zmg": datos.zona_zmg.strip(),
            "notas": (datos.notas or "").strip(),
            "total": total,
            "estado": "pendiente_bd",
            "creada_en": ahora,
            "token_recibido": True,
            "token_preview": f"{token[:8]}..." if len(token) > 8 else "***",
        },
    }
