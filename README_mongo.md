# Parte MongoDB (Integrante 3)

## Donde va cada archivo en el repositorio

    scripts/mongo-init.js        colecciones, validacion $jsonSchema e indices
    scripts/seed_mongo.py        genera seeds.json con Faker y lo importa a Mongo
    backend/mongo_api.py         endpoints GET, POST, PUT, DELETE
    frontend/mongo.html          pantalla con tabla y formulario
    tests/test_mongo_api.py      pruebas (para la seccion 7 del reporte)

## Instalar

    pip install fastapi uvicorn pymongo
    (faker, psycopg2-binary, python-dotenv y bcrypt ya estan en requirements.txt)
    Para las pruebas: pip install pytest httpx mongomock

Agregar a .env.example:

    MONGO_URI=mongodb://localhost:27017
    MONGO_DB=urvalue

## Orden para correrlo

1. PostgreSQL: schema.sql y despues scripts/seeder.py (ya existen)
2. Mongo: mongosh "mongodb://localhost:27017" scripts/mongo-init.js
3. Datos: python scripts/seed_mongo.py --importar
   (lee los ids de PostgreSQL, crea seeds.json y lo importa)
4. Probar solo esta parte: uvicorn backend.mongo_api:app --reload
   y abrir http://localhost:8000/mongo

Hay que correr seed_mongo.py en la computadora de cada quien: los UUID de
usuarios cambian cada vez que se corre seeder.py, y los documentos de Mongo
tienen que usar los de esa base. El seeds.json que se suba al repo debe salir
de la base del equipo.

## Conectarlo al backend del equipo

En el main del backend:

    from backend.mongo_api import router as mongo_router
    app.include_router(mongo_router)

Proteccion con JWT: en backend/mongo_api.py, buscar el bloque "Autenticacion"
y poner la funcion que valida el token en el backend del Integrante 1. Debe
levantar HTTPException 401 si no hay token valido. Mientras no exista
backend.auth.get_current_user, los endpoints quedan abiertos y sale un aviso.
La pantalla manda el token guardado en localStorage ("token" o "access_token").

## Que hace el backend ademas del CRUD

- Mongo no tiene llaves foraneas, asi que antes de guardar comprueba en
  PostgreSQL que existan usuario_id, zona_id y propiedad_id. Si no, responde 422.
  Se puede apagar con VALIDAR_REFERENCIAS_PG=false.
- Las fechas llegan como texto ISO 8601 y se guardan como Date (el indice TTL
  de logs_acceso lo necesita).
- caracteristicas tiene indice unico por propiedad_id: duplicado responde 409.
- La validacion $jsonSchema de Mongo (codigo 121) se traduce a un 422.

## Endpoints

    GET    /api/mongo/colecciones
    GET    /api/mongo/{coleccion}?limit=50&skip=0
    GET    /api/mongo/{coleccion}/{id}
    POST   /api/mongo/{coleccion}
    PUT    /api/mongo/{coleccion}/{id}
    DELETE /api/mongo/{coleccion}/{id}

Colecciones: logs_auditoria, logs_acceso, reportes_contenido, caracteristicas,
resenas_propiedad, historial_busquedas, alertas.

## Colecciones e indices

    logs_auditoria      indices: (usuario_id, fecha), accion
    logs_acceso         TTL de 30 dias sobre fecha, (usuario_id, fecha)
    reportes_contenido  (zona_id, fecha_creacion), usuario_id
    caracteristicas     unico propiedad_id, tipo
    resenas_propiedad   (propiedad_id, fecha), unico (usuario_id, propiedad_id)
    historial_busquedas (usuario_id, fecha)
    alertas             (usuario_id, leida, fecha)
