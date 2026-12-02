-- pruebas_triggers.sql  (Integrante 2)
-- Comprueba que los triggers de solo insercion funcionan.
-- Correr DESPUES de schema.sql y seeder.py:
--     psql -U postgres -d UrValue_db -f scripts/pruebas_triggers.sql
-- Todo va dentro de una transaccion con ROLLBACK al final: no deja basura en la base.

\set ON_ERROR_STOP off
\echo '=================================================='
\echo ' PRUEBAS DE TRIGGERS - UrValue'
\echo '=================================================='

BEGIN;

-- Datos de prueba propios (no dependen del seeder)
INSERT INTO roles (nombre) VALUES ('rol_prueba_trigger');
INSERT INTO usuarios (rol_id, nombre, apellido, email, password_hash)
SELECT rol_id, 'Prueba', 'Trigger', 'prueba.trigger@urvalue.test', 'x'
FROM roles WHERE nombre = 'rol_prueba_trigger';
INSERT INTO planes (nombre, precio_mensual) VALUES ('Plan prueba trigger', 100);
INSERT INTO suscripciones (usuario_id, plan_id)
SELECT u.usuario_id, p.plan_id FROM usuarios u, planes p
WHERE u.email = 'prueba.trigger@urvalue.test' AND p.nombre = 'Plan prueba trigger';
INSERT INTO pagos (suscripcion_id, monto)
SELECT suscripcion_id, 100 FROM suscripciones s JOIN usuarios u USING (usuario_id)
WHERE u.email = 'prueba.trigger@urvalue.test';

-- ---------------------------------------------------------------
\echo ''
\echo '--- PRUEBA 1: INSERT en historial_pagos (debe FUNCIONAR) ---'
INSERT INTO historial_pagos (pago_id, factura_url)
SELECT p.pago_id, 'https://facturas.urvalue.test/prueba.pdf'
FROM pagos p JOIN suscripciones s USING (suscripcion_id) JOIN usuarios u USING (usuario_id)
WHERE u.email = 'prueba.trigger@urvalue.test'
RETURNING historial_pago_id, pago_id, factura_url;

SAVEPOINT antes_update_historial;
\echo '--- PRUEBA 2: UPDATE en historial_pagos (debe FALLAR por el trigger) ---'
UPDATE historial_pagos SET factura_url = 'https://modificada.pdf'
WHERE factura_url = 'https://facturas.urvalue.test/prueba.pdf';
ROLLBACK TO SAVEPOINT antes_update_historial;

SAVEPOINT antes_delete_historial;
\echo '--- PRUEBA 3: DELETE en historial_pagos (debe FALLAR por el trigger) ---'
DELETE FROM historial_pagos WHERE factura_url = 'https://facturas.urvalue.test/prueba.pdf';
ROLLBACK TO SAVEPOINT antes_delete_historial;

\echo '--- Comprobacion: el registro sigue intacto (debe salir 1 fila con la URL original) ---'
SELECT historial_pago_id, factura_url FROM historial_pagos
WHERE factura_url = 'https://facturas.urvalue.test/prueba.pdf';

-- ---------------------------------------------------------------
\echo ''
\echo '--- PRUEBA 4: INSERT en eventos_auditoria (debe FUNCIONAR) ---'
INSERT INTO eventos_auditoria (usuario_id, accion)
SELECT usuario_id, 'PRUEBA_TRIGGER' FROM usuarios WHERE email = 'prueba.trigger@urvalue.test'
RETURNING evento_id, accion;

SAVEPOINT antes_update_auditoria;
\echo '--- PRUEBA 5: UPDATE en eventos_auditoria (debe FALLAR por el trigger) ---'
UPDATE eventos_auditoria SET accion = 'ACCION_ALTERADA' WHERE accion = 'PRUEBA_TRIGGER';
ROLLBACK TO SAVEPOINT antes_update_auditoria;

SAVEPOINT antes_delete_auditoria;
\echo '--- PRUEBA 6: DELETE en eventos_auditoria (debe FALLAR por el trigger) ---'
DELETE FROM eventos_auditoria WHERE accion = 'PRUEBA_TRIGGER';
ROLLBACK TO SAVEPOINT antes_delete_auditoria;

\echo '--- Comprobacion: el evento sigue intacto (debe salir 1 fila PRUEBA_TRIGGER) ---'
SELECT evento_id, accion FROM eventos_auditoria WHERE accion = 'PRUEBA_TRIGGER';

-- ---------------------------------------------------------------
\echo ''
\echo '--- PRUEBA 7: borrar un pago que ya tiene factura (debe FALLAR por llave foranea RESTRICT) ---'
SAVEPOINT antes_delete_pago;
DELETE FROM pagos WHERE pago_id = (
    SELECT pago_id FROM historial_pagos WHERE factura_url = 'https://facturas.urvalue.test/prueba.pdf');
ROLLBACK TO SAVEPOINT antes_delete_pago;

ROLLBACK;
\echo ''
\echo 'Listo. Se hizo ROLLBACK: la base queda como estaba.'
