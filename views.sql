BEGIN;

DROP VIEW IF EXISTS v_ranking_zonas, v_propiedades_detalle, v_reporte_ingresos_planes;

CREATE VIEW v_ranking_zonas AS
WITH ultimo_score AS (
    SELECT DISTINCT ON (zona_id) zona_id, score_general, fecha_registro
    FROM historial_indices_zona
    ORDER BY zona_id, fecha_registro DESC
),
ultimos_indicadores AS (
    SELECT DISTINCT ON (zi.zona_id, zi.indicador_id)
           zi.zona_id, i.codigo, zi.valor
    FROM zona_indicadores zi
    JOIN indicadores i ON i.indicador_id = zi.indicador_id
    ORDER BY zi.zona_id, zi.indicador_id, zi.fecha_calculo DESC
),
indicadores_zona AS (
    SELECT zona_id,
           MAX(valor) FILTER (WHERE codigo = 'SEG_01')  AS seguridad,
           MAX(valor) FILTER (WHERE codigo = 'PLUS_01') AS plusvalia,
           MAX(valor) FILTER (WHERE codigo = 'MOB_01')  AS movilidad,
           MAX(valor) FILTER (WHERE codigo = 'SER_01')  AS servicios_publicos,
           MAX(valor) FILTER (WHERE codigo = 'VER_01')  AS areas_verdes,
           ROUND(AVG(valor), 2)                         AS promedio_indicadores
    FROM ultimos_indicadores
    GROUP BY zona_id
),
resumen_propiedades AS (
    SELECT zona_id,
           COUNT(*)                                       AS total_propiedades,
           ROUND(AVG(precio), 2)                          AS precio_promedio,
           ROUND(AVG(precio / NULLIF(superficie_m2, 0)), 2) AS precio_m2_promedio
    FROM propiedades
    GROUP BY zona_id
)
SELECT
    z.zona_id,
    z.nombre                                AS zona,
    m.nombre                                AS municipio,
    z.tipo_zona,
    z.codigo_postal,
    us.score_general,
    us.fecha_registro                       AS fecha_score,
    iz.seguridad,
    iz.plusvalia,
    iz.movilidad,
    iz.servicios_publicos,
    iz.areas_verdes,
    iz.promedio_indicadores,
    COALESCE(rp.total_propiedades, 0)       AS total_propiedades,
    rp.precio_promedio,
    rp.precio_m2_promedio,
    (SELECT COUNT(*) FROM escuelas e           WHERE e.zona_id  = z.zona_id) AS escuelas,
    (SELECT COUNT(*) FROM hospitales h         WHERE h.zona_id  = z.zona_id) AS hospitales,
    (SELECT COUNT(*) FROM parques pa           WHERE pa.zona_id = z.zona_id) AS parques,
    (SELECT COUNT(*) FROM transporte_publico t WHERE t.zona_id  = z.zona_id) AS estaciones_transporte,
    RANK() OVER (ORDER BY us.score_general DESC NULLS LAST)                          AS ranking_general,
    RANK() OVER (PARTITION BY z.municipio_id ORDER BY us.score_general DESC NULLS LAST) AS ranking_en_municipio
FROM zonas z
JOIN municipios m             ON m.municipio_id = z.municipio_id
LEFT JOIN ultimo_score us     ON us.zona_id = z.zona_id
LEFT JOIN indicadores_zona iz ON iz.zona_id = z.zona_id
LEFT JOIN resumen_propiedades rp ON rp.zona_id = z.zona_id;

CREATE VIEW v_propiedades_detalle AS
SELECT
    pr.propiedad_id,
    pr.titulo,
    pr.precio,
    pr.superficie_m2,
    ROUND(pr.precio / NULLIF(pr.superficie_m2, 0), 2)               AS precio_m2,
    z.nombre                                                        AS zona,
    z.tipo_zona,
    m.nombre                                                        AS municipio,
    ROUND(AVG(pr.precio) OVER (PARTITION BY pr.zona_id), 2)         AS precio_promedio_zona,
    ROUND((pr.precio / AVG(pr.precio) OVER (PARTITION BY pr.zona_id) - 1) * 100, 1)
                                                                    AS diferencia_vs_zona_pct,
    u.nombre || ' ' || u.apellido                                   AS agente,
    u.email                                                         AS email_agente,
    a.licencia_inmobiliaria,
    i.nombre_comercial                                              AS inmobiliaria,
    COALESCE(c.total_contactos, 0)                                  AS total_contactos,
    COALESCE(f.total_favoritos, 0)                                  AS total_favoritos
FROM propiedades pr
JOIN zonas z         ON z.zona_id = pr.zona_id
JOIN municipios m    ON m.municipio_id = z.municipio_id
JOIN agentes a       ON a.agente_id = pr.agente_id
JOIN usuarios u      ON u.usuario_id = a.usuario_id
JOIN inmobiliarias i ON i.inmobiliaria_id = a.inmobiliaria_id
LEFT JOIN (
    SELECT propiedad_id, COUNT(*) AS total_contactos
    FROM contactos_propiedad
    GROUP BY propiedad_id
) c ON c.propiedad_id = pr.propiedad_id
LEFT JOIN (
    SELECT propiedad_id, COUNT(*) AS total_favoritos
    FROM favoritos
    WHERE propiedad_id IS NOT NULL
    GROUP BY propiedad_id
) f ON f.propiedad_id = pr.propiedad_id;

CREATE VIEW v_reporte_ingresos_planes AS
SELECT
    pl.plan_id,
    pl.nombre                                                        AS plan,
    pl.precio_mensual,
    COUNT(s.suscripcion_id)                                          AS total_suscripciones,
    COUNT(s.suscripcion_id) FILTER (WHERE s.estado = 'Activa')       AS activas,
    COUNT(s.suscripcion_id) FILTER (WHERE s.estado = 'Cancelada')    AS canceladas,
    COUNT(s.suscripcion_id) FILTER (WHERE s.estado = 'Vencida')      AS vencidas,
    ROUND(100.0 * COUNT(s.suscripcion_id) FILTER (WHERE s.estado = 'Activa')
          / NULLIF(COUNT(s.suscripcion_id), 0), 1)                   AS porcentaje_activas,
    COALESCE(SUM(pg.total_pagos), 0)                                 AS total_pagos,
    COALESCE(SUM(pg.facturas), 0)                                    AS facturas_emitidas,
    COALESCE(SUM(pg.monto_total), 0)                                 AS ingresos_totales,
    COUNT(s.suscripcion_id) FILTER (WHERE s.estado = 'Activa') * pl.precio_mensual
                                                                     AS ingreso_mensual_recurrente,
    ROUND(100.0 * SUM(pg.monto_total)
          / NULLIF(SUM(SUM(pg.monto_total)) OVER (), 0), 1)          AS porcentaje_del_total
FROM planes pl
LEFT JOIN suscripciones s ON s.plan_id = pl.plan_id
LEFT JOIN (
    SELECT p.suscripcion_id,
           COUNT(p.pago_id)             AS total_pagos,
           SUM(p.monto)                 AS monto_total,
           COUNT(hp.historial_pago_id)  AS facturas
    FROM pagos p
    LEFT JOIN historial_pagos hp ON hp.pago_id = p.pago_id
    GROUP BY p.suscripcion_id
) pg ON pg.suscripcion_id = s.suscripcion_id
GROUP BY pl.plan_id, pl.nombre, pl.precio_mensual;

COMMIT;
