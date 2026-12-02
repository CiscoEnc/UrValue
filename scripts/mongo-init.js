// mongo-init.js
// Crea las colecciones documentales de UrValue Analytics en MongoDB,
// con validacion $jsonSchema e indices.
//
// Como correrlo:
//   mongosh "mongodb://localhost:27017" scripts/mongo-init.js
//
// Se puede correr varias veces: si la coleccion ya existe, solo actualiza
// su validacion (collMod) y crea los indices que falten.
//
// Los ids que vienen de PostgreSQL se guardan asi:
//   usuario_id  -> string (UUID de 36 caracteres)
//   zona_id, propiedad_id -> numero entero
// MongoDB no valida llaves foraneas, eso lo cuida la aplicacion.
// Las fechas son tipo Date (se muestran como ISO 8601, por ejemplo
// 2026-12-01T20:15:00.000Z).

const NOMBRE_DB = "urvalue";
const dbu = db.getSiblingDB(NOMBRE_DB);

const UUID_REGEX = "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$";
const ENTERO = ["int", "long"];

function crearOActualizar(nombre, validador) {
  const existe = dbu.getCollectionNames().includes(nombre);
  if (!existe) {
    dbu.createCollection(nombre, {
      validator: validador,
      validationLevel: "strict",
      validationAction: "error",
    });
    print("Coleccion creada: " + nombre);
  } else {
    dbu.runCommand({
      collMod: nombre,
      validator: validador,
      validationLevel: "strict",
      validationAction: "error",
    });
    print("Coleccion actualizada: " + nombre);
  }
}

// ---------------------------------------------------------------
// 1. logs_auditoria: que hizo cada usuario (cada accion trae un
//    detalle distinto, por eso va en un documento flexible)
// ---------------------------------------------------------------
crearOActualizar("logs_auditoria", {
  $jsonSchema: {
    bsonType: "object",
    required: ["usuario_id", "accion", "fecha"],
    properties: {
      usuario_id: { bsonType: "string", pattern: UUID_REGEX,
        description: "UUID del usuario en PostgreSQL (usuarios.usuario_id)" },
      accion: { bsonType: "string", minLength: 3, maxLength: 100,
        description: "Ej. CREAR_PROPIEDAD, UPDATE_ZONA" },
      entidad: { bsonType: "string", maxLength: 100,
        description: "Tabla afectada, ej. propiedades" },
      entidad_id: { bsonType: ["string", "int", "long"],
        description: "Id del registro afectado en PostgreSQL" },
      detalle: { bsonType: "object",
        description: "Valores anterior y nuevo, cambia segun la accion" },
      ip: { bsonType: "string", maxLength: 45 },
      fecha: { bsonType: "date", description: "Fecha y hora del evento (ISO 8601)" },
    },
  },
});
dbu.logs_auditoria.createIndex({ usuario_id: 1, fecha: -1 }, { name: "idx_auditoria_usuario_fecha" });
dbu.logs_auditoria.createIndex({ accion: 1 }, { name: "idx_auditoria_accion" });

// ---------------------------------------------------------------
// 2. logs_acceso: inicios de sesion. El indice TTL borra solo los
//    documentos con mas de 30 dias.
// ---------------------------------------------------------------
crearOActualizar("logs_acceso", {
  $jsonSchema: {
    bsonType: "object",
    required: ["usuario_id", "evento", "fecha"],
    properties: {
      usuario_id: { bsonType: "string", pattern: UUID_REGEX },
      evento: { enum: ["login_ok", "login_fallido", "logout"],
        description: "Tipo de evento de acceso" },
      ip: { bsonType: "string", maxLength: 45 },
      user_agent: { bsonType: "string", maxLength: 300 },
      fecha: { bsonType: "date", description: "Debe ser tipo Date para que funcione el TTL" },
    },
  },
});
dbu.logs_acceso.createIndex({ fecha: 1 }, { name: "ttl_acceso_30_dias", expireAfterSeconds: 60 * 60 * 24 * 30 });
dbu.logs_acceso.createIndex({ usuario_id: 1, fecha: -1 }, { name: "idx_acceso_usuario_fecha" });

// ---------------------------------------------------------------
// 3. reportes_contenido: reportes con estructura anidada (secciones,
//    indicadores) que en SQL necesitarian varias tablas
// ---------------------------------------------------------------
crearOActualizar("reportes_contenido", {
  $jsonSchema: {
    bsonType: "object",
    required: ["usuario_id", "zona_id", "titulo", "fecha_creacion"],
    properties: {
      usuario_id: { bsonType: "string", pattern: UUID_REGEX },
      zona_id: { bsonType: ENTERO, minimum: 1,
        description: "Id de la zona en PostgreSQL (zonas.zona_id)" },
      titulo: { bsonType: "string", minLength: 3, maxLength: 255 },
      secciones: {
        bsonType: "array",
        items: {
          bsonType: "object",
          required: ["titulo", "contenido"],
          properties: {
            titulo: { bsonType: "string" },
            contenido: { bsonType: "string" },
          },
        },
      },
      indicadores: {
        bsonType: "array",
        items: {
          bsonType: "object",
          required: ["codigo", "valor"],
          properties: {
            codigo: { bsonType: "string" },
            valor: { bsonType: ["double", "int", "long", "decimal"], minimum: 1, maximum: 10 },
          },
        },
      },
      fecha_creacion: { bsonType: "date" },
    },
  },
});
dbu.reportes_contenido.createIndex({ zona_id: 1, fecha_creacion: -1 }, { name: "idx_reportes_zona_fecha" });
dbu.reportes_contenido.createIndex({ usuario_id: 1 }, { name: "idx_reportes_usuario" });

// ---------------------------------------------------------------
// 4. caracteristicas: atributos de propiedades que cambian segun el
//    tipo (una casa tiene jardin, un departamento tiene piso)
// ---------------------------------------------------------------
crearOActualizar("caracteristicas", {
  $jsonSchema: {
    bsonType: "object",
    required: ["propiedad_id", "tipo", "atributos"],
    properties: {
      propiedad_id: { bsonType: ENTERO, minimum: 1,
        description: "Id en PostgreSQL (propiedades.propiedad_id)" },
      tipo: { enum: ["casa", "departamento", "terreno", "local"] },
      atributos: { bsonType: "object",
        description: "Campos distintos segun el tipo de propiedad" },
      etiquetas: { bsonType: "array", items: { bsonType: "string" } },
      fecha_actualizacion: { bsonType: "date" },
    },
  },
});
// Una propiedad solo tiene un documento de caracteristicas
dbu.caracteristicas.createIndex({ propiedad_id: 1 }, { name: "uq_caracteristicas_propiedad", unique: true });
dbu.caracteristicas.createIndex({ tipo: 1 }, { name: "idx_caracteristicas_tipo" });

// ---------------------------------------------------------------
// 5. resenas_propiedad: opiniones de usuarios sobre una propiedad, con
//    respuestas anidadas dentro del mismo documento
// ---------------------------------------------------------------
crearOActualizar("resenas_propiedad", {
  $jsonSchema: {
    bsonType: "object",
    required: ["usuario_id", "propiedad_id", "calificacion", "fecha"],
    properties: {
      usuario_id: { bsonType: "string", pattern: UUID_REGEX },
      propiedad_id: { bsonType: ENTERO, minimum: 1,
        description: "Id en PostgreSQL (propiedades.propiedad_id)" },
      calificacion: { bsonType: ENTERO, minimum: 1, maximum: 5 },
      comentario: { bsonType: "string", maxLength: 1000 },
      etiquetas: { bsonType: "array", items: { bsonType: "string" } },
      respuestas: {
        bsonType: "array",
        items: {
          bsonType: "object",
          required: ["usuario_id", "texto"],
          properties: {
            usuario_id: { bsonType: "string", pattern: UUID_REGEX },
            texto: { bsonType: "string", maxLength: 500 },
          },
        },
      },
      fecha: { bsonType: "date" },
    },
  },
});
dbu.resenas_propiedad.createIndex({ propiedad_id: 1, fecha: -1 }, { name: "idx_resenas_propiedad_fecha" });
// Un usuario solo reseña una vez cada propiedad
dbu.resenas_propiedad.createIndex({ usuario_id: 1, propiedad_id: 1 }, { name: "uq_resenas_usuario_propiedad", unique: true });

// ---------------------------------------------------------------
// 6. historial_busquedas: filtros que uso cada usuario. Los filtros
//    cambian en cada busqueda (a veces precio, a veces municipio...)
// ---------------------------------------------------------------
crearOActualizar("historial_busquedas", {
  $jsonSchema: {
    bsonType: "object",
    required: ["usuario_id", "filtros", "fecha"],
    properties: {
      usuario_id: { bsonType: "string", pattern: UUID_REGEX },
      filtros: { bsonType: "object",
        description: "Filtros usados, distintos en cada busqueda" },
      resultados: { bsonType: ENTERO, minimum: 0 },
      fecha: { bsonType: "date" },
    },
  },
});
dbu.historial_busquedas.createIndex({ usuario_id: 1, fecha: -1 }, { name: "idx_busquedas_usuario_fecha" });

// ---------------------------------------------------------------
// 7. alertas: avisos para el usuario con datos distintos segun el tipo
// ---------------------------------------------------------------
crearOActualizar("alertas", {
  $jsonSchema: {
    bsonType: "object",
    required: ["usuario_id", "tipo", "mensaje", "leida", "fecha"],
    properties: {
      usuario_id: { bsonType: "string", pattern: UUID_REGEX },
      tipo: { enum: ["zona_nueva", "bajada_precio", "pago", "sistema"] },
      mensaje: { bsonType: "string", minLength: 3, maxLength: 300 },
      datos: { bsonType: "object",
        description: "Datos extra segun el tipo (zona_id, monto, etc.)" },
      leida: { bsonType: "bool" },
      fecha: { bsonType: "date" },
    },
  },
});
dbu.alertas.createIndex({ usuario_id: 1, leida: 1, fecha: -1 }, { name: "idx_alertas_usuario_leida_fecha" });

print("Listo. Colecciones en " + NOMBRE_DB + ": " + dbu.getCollectionNames().join(", "));
