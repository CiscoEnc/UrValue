-- schema.sql
-- UrValue Analytics - Esquema relacional para PostgreSQL

-- Si tu version de PostgreSQL es menor a 13, descomenta esta linea:
-- CREATE EXTENSION IF NOT EXISTS pgcrypto;

BEGIN;

DROP TABLE IF EXISTS
    actualizaciones_datos, eventos_auditoria, estadisticas_notificaciones,
    preferencias_notificacion, notificaciones, historial_pagos, pagos,
    suscripciones, planes, transporte_publico, parques, hospitales, escuelas,
    reportes_generados, detalle_comparaciones, comparaciones, favoritos,
    contactos_propiedad, propiedades, agentes, inmobiliarias,
    versiones_indicadores, historial_indices_zona, zona_indicadores,
    indicadores, zonas, municipios, sesiones, usuarios, roles_permisos,
    permisos, roles
CASCADE;
DROP FUNCTION IF EXISTS fn_solo_insercion() CASCADE;

-- MODULO 1: USUARIOS Y SEGURIDAD

CREATE TABLE roles (
    rol_id      INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre      VARCHAR(50) NOT NULL UNIQUE,
    descripcion TEXT
);

CREATE TABLE permisos (
    permiso_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo      VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT
);

CREATE TABLE roles_permisos (
    rol_id      INT NOT NULL REFERENCES roles(rol_id) ON DELETE CASCADE,
    permiso_id  INT NOT NULL REFERENCES permisos(permiso_id) ON DELETE CASCADE,
    PRIMARY KEY (rol_id, permiso_id)
);

CREATE TABLE usuarios (
    usuario_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rol_id         INT NOT NULL REFERENCES roles(rol_id) ON DELETE RESTRICT,
    nombre         VARCHAR(100) NOT NULL,
    apellido       VARCHAR(100) NOT NULL,
    email          VARCHAR(255) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,   -- hash argon2id, nunca texto plano
    telefono       VARCHAR(20),
    activo         BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_usuarios_email CHECK (email LIKE '%_@_%._%')
);

-- Evita que Juan@mail.com y juan@mail.com cuenten como correos distintos
CREATE UNIQUE INDEX uq_usuarios_email_lower ON usuarios (LOWER(email));

CREATE TABLE sesiones (
    sesion_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id     UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE CASCADE,
    refresh_token  TEXT NOT NULL,
    expira_en      TIMESTAMP NOT NULL,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW()
);

-- MODULO 2: ZONAS E INDICADORES

CREATE TABLE municipios (
    municipio_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre       VARCHAR(100) NOT NULL,
    estado       VARCHAR(100) NOT NULL DEFAULT 'Jalisco',
    UNIQUE (nombre, estado)
);

CREATE TABLE zonas (
    zona_id       INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    municipio_id  INT NOT NULL REFERENCES municipios(municipio_id) ON DELETE RESTRICT,
    nombre        VARCHAR(150) NOT NULL,
    codigo_postal VARCHAR(5),
    tipo_zona     VARCHAR(30) NOT NULL,
    UNIQUE (municipio_id, nombre),
    CONSTRAINT chk_zonas_cp CHECK (codigo_postal IS NULL OR codigo_postal ~ '^[0-9]{5}$'),
    CONSTRAINT chk_zonas_tipo CHECK (tipo_zona IN ('Residencial','Comercial','Industrial','Mixto'))
);

CREATE TABLE indicadores (
    indicador_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo       VARCHAR(50) NOT NULL UNIQUE,
    nombre       VARCHAR(100) NOT NULL,
    categoria    VARCHAR(100)
);

CREATE TABLE zona_indicadores (
    zona_indicador_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zona_id           INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    indicador_id      INT NOT NULL REFERENCES indicadores(indicador_id) ON DELETE RESTRICT,
    valor             NUMERIC(4,2) NOT NULL,
    fecha_calculo     DATE NOT NULL DEFAULT CURRENT_DATE,
    UNIQUE (zona_id, indicador_id, fecha_calculo),
    CONSTRAINT chk_zona_ind_valor CHECK (valor BETWEEN 1 AND 10)
);

CREATE TABLE historial_indices_zona (
    historial_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zona_id        INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    score_general  NUMERIC(4,2) NOT NULL,
    fecha_registro DATE NOT NULL DEFAULT CURRENT_DATE,
    CONSTRAINT chk_historial_score CHECK (score_general BETWEEN 1 AND 10)
);

CREATE TABLE versiones_indicadores (
    version_id        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    indicador_id      INT NOT NULL REFERENCES indicadores(indicador_id) ON DELETE CASCADE,
    version_algoritmo VARCHAR(50) NOT NULL
);

-- MODULO 3: INMOBILIARIO

CREATE TABLE inmobiliarias (
    inmobiliaria_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_comercial VARCHAR(150) NOT NULL,
    rfc              VARCHAR(13) NOT NULL UNIQUE
);

CREATE TABLE agentes (
    agente_id             INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id            UUID NOT NULL UNIQUE REFERENCES usuarios(usuario_id) ON DELETE RESTRICT,
    inmobiliaria_id       INT NOT NULL REFERENCES inmobiliarias(inmobiliaria_id) ON DELETE RESTRICT,
    licencia_inmobiliaria VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE propiedades (
    propiedad_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    agente_id     INT NOT NULL REFERENCES agentes(agente_id) ON DELETE RESTRICT,
    zona_id       INT NOT NULL REFERENCES zonas(zona_id) ON DELETE RESTRICT,
    titulo        VARCHAR(255) NOT NULL,
    precio        NUMERIC(14,2) NOT NULL,
    superficie_m2 NUMERIC(10,2),
    CONSTRAINT chk_prop_precio CHECK (precio > 0),
    CONSTRAINT chk_prop_superficie CHECK (superficie_m2 IS NULL OR superficie_m2 > 0)
);

CREATE TABLE contactos_propiedad (
    contacto_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    propiedad_id   INT NOT NULL REFERENCES propiedades(propiedad_id) ON DELETE CASCADE,
    usuario_id     UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE CASCADE,
    mensaje        TEXT NOT NULL,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW()
);

-- MODULO 4: INTERACCION DEL USUARIO

CREATE TABLE favoritos (
    favorito_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id     UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE CASCADE,
    zona_id        INT REFERENCES zonas(zona_id) ON DELETE CASCADE,
    propiedad_id   INT REFERENCES propiedades(propiedad_id) ON DELETE CASCADE,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW(),
    -- un favorito es una zona o una propiedad, nunca las dos ni ninguna
    CONSTRAINT chk_favoritos_uno CHECK (num_nonnulls(zona_id, propiedad_id) = 1),
    -- no repetir el mismo favorito por usuario
    UNIQUE (usuario_id, zona_id),
    UNIQUE (usuario_id, propiedad_id)
);

CREATE TABLE comparaciones (
    comparacion_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id         UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE CASCADE,
    nombre_comparacion VARCHAR(150) NOT NULL,
    fecha_creacion     TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE detalle_comparaciones (
    comparacion_id INT NOT NULL REFERENCES comparaciones(comparacion_id) ON DELETE CASCADE,
    zona_id        INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    PRIMARY KEY (comparacion_id, zona_id)
);

CREATE TABLE reportes_generados (
    reporte_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id     UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE CASCADE,
    zona_id        INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    titulo         VARCHAR(255) NOT NULL,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW()
);

-- MODULO 5: SERVICIOS URBANOS

CREATE TABLE escuelas (
    escuela_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zona_id    INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    nombre     VARCHAR(150) NOT NULL
);

CREATE TABLE hospitales (
    hospital_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zona_id     INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    nombre      VARCHAR(150) NOT NULL
);

CREATE TABLE parques (
    parque_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zona_id   INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    nombre    VARCHAR(150) NOT NULL
);

CREATE TABLE transporte_publico (
    transporte_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zona_id       INT NOT NULL REFERENCES zonas(zona_id) ON DELETE CASCADE,
    nombre        VARCHAR(150) NOT NULL
);

-- MODULO 6: SUSCRIPCIONES Y PAGOS

CREATE TABLE planes (
    plan_id        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre         VARCHAR(50) NOT NULL UNIQUE,
    precio_mensual NUMERIC(10,2) NOT NULL,
    CONSTRAINT chk_planes_precio CHECK (precio_mensual >= 0)
);

CREATE TABLE suscripciones (
    suscripcion_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id     UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE RESTRICT,
    plan_id        INT NOT NULL REFERENCES planes(plan_id) ON DELETE RESTRICT,
    estado         VARCHAR(20) NOT NULL DEFAULT 'Activa',
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_susc_estado CHECK (estado IN ('Activa','Cancelada','Vencida'))
);

CREATE TABLE pagos (
    pago_id        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    suscripcion_id INT NOT NULL REFERENCES suscripciones(suscripcion_id) ON DELETE RESTRICT,
    monto          NUMERIC(10,2) NOT NULL,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_pagos_monto CHECK (monto >= 0)
);

CREATE TABLE historial_pagos (
    historial_pago_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pago_id           INT NOT NULL UNIQUE REFERENCES pagos(pago_id) ON DELETE RESTRICT,
    factura_url       VARCHAR(500)
);

-- MODULO 7: NOTIFICACIONES

CREATE TABLE notificaciones (
    notificacion_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id      UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE CASCADE,
    titulo          VARCHAR(255) NOT NULL,
    fecha_creacion  TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE preferencias_notificacion (
    preferencia_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id      UUID NOT NULL UNIQUE REFERENCES usuarios(usuario_id) ON DELETE CASCADE,
    notificar_email BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE estadisticas_notificaciones (
    estadistica_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    notificacion_id BIGINT NOT NULL REFERENCES notificaciones(notificacion_id) ON DELETE CASCADE
);

-- MODULO 8: AUDITORIA Y SEGURIDAD

CREATE TABLE eventos_auditoria (
    evento_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id     UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE RESTRICT,
    accion         VARCHAR(100) NOT NULL,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE actualizaciones_datos (
    actualizacion_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id       UUID NOT NULL REFERENCES usuarios(usuario_id) ON DELETE RESTRICT,
    fuente_datos     VARCHAR(100) NOT NULL,
    fecha_creacion   TIMESTAMP NOT NULL DEFAULT NOW()
);

-- TABLAS DE SOLO INSERCION
-- La auditoria y el historial de pagos no se pueden modificar ni borrar

CREATE FUNCTION fn_solo_insercion() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'La tabla % es de solo insercion, no permite UPDATE ni DELETE', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_auditoria_solo_insercion
    BEFORE UPDATE OR DELETE ON eventos_auditoria
    FOR EACH ROW EXECUTE FUNCTION fn_solo_insercion();

CREATE TRIGGER trg_historial_pagos_solo_insercion
    BEFORE UPDATE OR DELETE ON historial_pagos
    FOR EACH ROW EXECUTE FUNCTION fn_solo_insercion();

-- INDICES EN LLAVES FORANEAS
-- PostgreSQL no los crea solo. Los que ya cubre un UNIQUE no se repiten.

CREATE INDEX idx_usuarios_rol            ON usuarios(rol_id);
CREATE INDEX idx_sesiones_usuario        ON sesiones(usuario_id);
CREATE INDEX idx_zona_ind_indicador      ON zona_indicadores(indicador_id);
CREATE INDEX idx_historial_zona          ON historial_indices_zona(zona_id, fecha_registro);
CREATE INDEX idx_versiones_indicador     ON versiones_indicadores(indicador_id);
CREATE INDEX idx_agentes_inmobiliaria    ON agentes(inmobiliaria_id);
CREATE INDEX idx_propiedades_zona        ON propiedades(zona_id);
CREATE INDEX idx_propiedades_agente      ON propiedades(agente_id);
CREATE INDEX idx_contactos_propiedad     ON contactos_propiedad(propiedad_id);
CREATE INDEX idx_contactos_usuario       ON contactos_propiedad(usuario_id);
CREATE INDEX idx_favoritos_zona          ON favoritos(zona_id);
CREATE INDEX idx_favoritos_propiedad     ON favoritos(propiedad_id);
CREATE INDEX idx_comparaciones_usuario   ON comparaciones(usuario_id);
CREATE INDEX idx_detalle_comp_zona       ON detalle_comparaciones(zona_id);
CREATE INDEX idx_reportes_usuario        ON reportes_generados(usuario_id);
CREATE INDEX idx_reportes_zona           ON reportes_generados(zona_id);
CREATE INDEX idx_escuelas_zona           ON escuelas(zona_id);
CREATE INDEX idx_hospitales_zona         ON hospitales(zona_id);
CREATE INDEX idx_parques_zona            ON parques(zona_id);
CREATE INDEX idx_transporte_zona         ON transporte_publico(zona_id);
CREATE INDEX idx_suscripciones_usuario   ON suscripciones(usuario_id);
CREATE INDEX idx_suscripciones_plan      ON suscripciones(plan_id);
CREATE INDEX idx_pagos_suscripcion       ON pagos(suscripcion_id);
CREATE INDEX idx_notificaciones_usuario  ON notificaciones(usuario_id);
CREATE INDEX idx_estadisticas_notif      ON estadisticas_notificaciones(notificacion_id);
CREATE INDEX idx_eventos_usuario         ON eventos_auditoria(usuario_id);
CREATE INDEX idx_actualizaciones_usuario ON actualizaciones_datos(usuario_id);

COMMIT;
