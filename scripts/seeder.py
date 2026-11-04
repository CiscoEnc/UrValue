import os
import random
import uuid
import bcrypt
import psycopg2
from psycopg2.extras import execute_values
from faker import Faker
from dotenv import load_dotenv

load_dotenv()

fake = Faker('es_MX')

DB_CONFIG = {
    "dbname": os.getenv("DB_NAME", "UrValue_db"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432))
}

def generate_bcrypt_hash(password: str = "Password123!") -> str:
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def main():
    print("Conectando a la base de datos PostgreSQL...")
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    
    print("Iniciando el proceso de Seeding...")
    
    try:
        hashed_password = generate_bcrypt_hash("Password123!")

        # ------------------------------------------------------------------
        # MODULO 1: USUARIOS Y SEGURIDAD
        # ------------------------------------------------------------------
        print("1/8 Poblando Módulo 1: Usuarios, Roles, Permisos y Sesiones...")
        
        roles_data = [
            ("Administrador", "Acceso total a la plataforma"),
            ("Agente Inmobiliario", "Gestión de propiedades y contactos"),
            ("Cliente", "Búsqueda, comparación y reporte de zonas"),
            ("Analista de Datos", "Mantenimiento de indicadores urbanos")
        ]
        cur.executemany("INSERT INTO roles (nombre, descripcion) VALUES (%s, %s) ON CONFLICT (nombre) DO NOTHING;", roles_data)
        conn.commit()

        cur.execute("SELECT rol_id, nombre FROM roles;")
        roles_dict = {row[1]: row[0] for row in cur.fetchall()}

        permisos_data = [
            ("VER_PROPIEDADES", "Permite visualizar el catálogo completo"),
            ("CREAR_PROPIEDADES", "Permite publicar nuevas ofertas"),
            ("EDITAR_PROPIEDADES", "Permite actualizar inmuebles"),
            ("GESTIONAR_ZONAS", "Permite editar índices de zona"),
            ("VER_REPORTES", "Permite generar reportes avanzados"),
            ("ADMIN_USUARIOS", "Administración total de cuentas")
        ]
        cur.executemany("INSERT INTO permisos (codigo, descripcion) VALUES (%s, %s) ON CONFLICT (codigo) DO NOTHING;", permisos_data)
        conn.commit()

        cur.execute("SELECT permiso_id FROM permisos;")
        permiso_ids = [row[0] for row in cur.fetchall()]

        roles_permisos_data = []
        for p_id in permiso_ids:
            roles_permisos_data.append((roles_dict["Administrador"], p_id))
        for p_id in permiso_ids[:3]:
            roles_permisos_data.append((roles_dict["Agente Inmobiliario"], p_id))
        roles_permisos_data.append((roles_dict["Cliente"], permiso_ids[0]))
        roles_permisos_data.append((roles_dict["Cliente"], permiso_ids[4]))
        cur.executemany("INSERT INTO roles_permisos (rol_id, permiso_id) VALUES (%s, %s) ON CONFLICT DO NOTHING;", roles_permisos_data)

        cur.execute("SELECT usuario_id FROM usuarios;")
        usuarios_ids = [row[0] for row in cur.fetchall()]

        if len(usuarios_ids) < 100:
            nuevos_usuarios = []
            for _ in range(100 - len(usuarios_ids)):
                u_id = str(uuid.uuid4())
                nuevos_usuarios.append((
                    u_id,
                    random.choice(list(roles_dict.values())),
                    fake.first_name(),
                    fake.last_name(),
                    fake.unique.email(),
                    hashed_password,
                    fake.phone_number()[:20],
                    True
                ))
                usuarios_ids.append(u_id)

            execute_values(cur, """
                INSERT INTO usuarios (usuario_id, rol_id, nombre, apellido, email, password_hash, telefono, activo)
                VALUES %s ON CONFLICT (email) DO NOTHING;
            """, nuevos_usuarios)
            conn.commit()

        sesiones_data = [
            (str(uuid.uuid4()), u_id, fake.sha256(), fake.date_time_between(start_date='now', end_date='+30d'))
            for u_id in random.sample(usuarios_ids, min(60, len(usuarios_ids)))
        ]
        execute_values(cur, """
            INSERT INTO sesiones (sesion_id, usuario_id, refresh_token, expira_en)
            VALUES %s ON CONFLICT DO NOTHING;
        """, sesiones_data)

        # ------------------------------------------------------------------
        # MODULO 2: ZONAS E INDICADORES
        # ------------------------------------------------------------------
        print("2/8 Poblando Módulo 2: Municipios, Zonas e Indicadores...")
        
        municipios_data = [
            ("Guadalajara", "Jalisco"),
            ("Zapopan", "Jalisco"),
            ("Tlaquepaque", "Jalisco"),
            ("Tonalá", "Jalisco"),
            ("Tlajomulco de Zúñiga", "Jalisco")
        ]
        cur.executemany("INSERT INTO municipios (nombre, estado) VALUES (%s, %s) ON CONFLICT (nombre, estado) DO NOTHING;", municipios_data)
        conn.commit()

        cur.execute("SELECT municipio_id FROM municipios;")
        municipio_ids = [row[0] for row in cur.fetchall()]

        cur.execute("SELECT zona_id FROM zonas;")
        zona_ids = [row[0] for row in cur.fetchall()]

        if not zona_ids:
            tipos_zona = ['Residencial', 'Comercial', 'Industrial', 'Mixto']
            zonas_data = []
            for m_id in municipio_ids:
                for i in range(5):
                    cp = f"{random.randint(44100, 45900):05d}"
                    zonas_data.append((
                        m_id,
                        f"Colonia {fake.street_name()} {i+1}",
                        cp,
                        random.choice(tipos_zona)
                    ))
            cur.executemany("INSERT INTO zonas (municipio_id, nombre, codigo_postal, tipo_zona) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING;", zonas_data)
            conn.commit()
            cur.execute("SELECT zona_id FROM zonas;")
            zona_ids = [row[0] for row in cur.fetchall()]

        indicadores_data = [
            ("SEG_01", "Índice de Seguridad", "Seguridad Pública"),
            ("PLUS_01", "Plusvalía Anual Estimada", "Economía"),
            ("MOB_01", "Accesibilidad y Movilidad", "Infraestructura"),
            ("SER_01", "Calidad de Servicios Públicos", "Servicios"),
            ("VER_01", "Áreas Verdes por Habitante", "Medio Ambiente")
        ]
        cur.executemany("INSERT INTO indicadores (codigo, nombre, categoria) VALUES (%s, %s, %s) ON CONFLICT (codigo) DO NOTHING;", indicadores_data)
        conn.commit()

        cur.execute("SELECT indicador_id FROM indicadores;")
        indicador_ids = [row[0] for row in cur.fetchall()]

        zona_ind_data = []
        historial_ind_data = []

        for z_id in zona_ids:
            for ind_id in indicador_ids:
                zona_ind_data.append((
                    z_id,
                    ind_id,
                    round(random.uniform(1.0, 10.0), 2),
                    fake.date_between(start_date='-30d', end_date='today')
                ))
            for _ in range(4):
                historial_ind_data.append((
                    z_id,
                    round(random.uniform(1.0, 10.0), 2),
                    fake.date_between(start_date='-1y', end_date='today')
                ))

        execute_values(cur, """
            INSERT INTO zona_indicadores (zona_id, indicador_id, valor, fecha_calculo)
            VALUES %s ON CONFLICT DO NOTHING;
        """, zona_ind_data)

        execute_values(cur, """
            INSERT INTO historial_indices_zona (zona_id, score_general, fecha_registro)
            VALUES %s ON CONFLICT DO NOTHING;
        """, historial_ind_data)

        versiones_data = [(ind_id, f"v{random.randint(1,3)}.{random.randint(0,9)}") for ind_id in indicador_ids]
        cur.executemany("INSERT INTO versiones_indicadores (indicador_id, version_algoritmo) VALUES (%s, %s) ON CONFLICT DO NOTHING;", versiones_data)

        # ------------------------------------------------------------------
        # MODULO 3: INMOBILIARIO
        # ------------------------------------------------------------------
        print("3/8 Poblando Módulo 3: Inmobiliarias, Agentes, Propiedades y Contactos...")
        
        inmobiliarias_data = [
            (f"Inmobiliaria {fake.company()}", fake.unique.bothify(text='???######???').upper()) 
            for _ in range(12)
        ]
        cur.executemany("INSERT INTO inmobiliarias (nombre_comercial, rfc) VALUES (%s, %s) ON CONFLICT (rfc) DO NOTHING;", inmobiliarias_data)
        conn.commit()

        cur.execute("SELECT inmobiliaria_id FROM inmobiliarias;")
        inmobiliaria_ids = [row[0] for row in cur.fetchall()]

        cur.execute("SELECT agente_id FROM agentes;")
        agente_ids = [row[0] for row in cur.fetchall()]

        if not agente_ids:
            agentes_usuarios = random.sample(usuarios_ids, 15)
            agentes_data = [
                (u_id, random.choice(inmobiliaria_ids), f"LIC-INM-{random.randint(10000, 99999)}")
                for u_id in agentes_usuarios
            ]
            cur.executemany("INSERT INTO agentes (usuario_id, inmobiliaria_id, licencia_inmobiliaria) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING;", agentes_data)
            conn.commit()
            cur.execute("SELECT agente_id FROM agentes;")
            agente_ids = [row[0] for row in cur.fetchall()]

        cur.execute("SELECT propiedad_id FROM propiedades;")
        propiedad_ids = [row[0] for row in cur.fetchall()]

        if not propiedad_ids:
            propiedades_data = []
            for _ in range(150):
                propiedades_data.append((
                    random.choice(agente_ids),
                    random.choice(zona_ids),
                    f"Casa/Depto en {fake.street_name()}",
                    round(random.uniform(950000.0, 18000000.0), 2),
                    round(random.uniform(50.0, 450.0), 2)
                ))
            cur.executemany("""
                INSERT INTO propiedades (agente_id, zona_id, titulo, precio, superficie_m2)
                VALUES (%s, %s, %s, %s, %s);
            """, propiedades_data)
            conn.commit()
            cur.execute("SELECT propiedad_id FROM propiedades;")
            propiedad_ids = [row[0] for row in cur.fetchall()]

        contactos_data = [
            (random.choice(propiedad_ids), random.choice(usuarios_ids), fake.text(max_nb_chars=120))
            for _ in range(120)
        ]
        execute_values(cur, """
            INSERT INTO contactos_propiedad (propiedad_id, usuario_id, mensaje)
            VALUES %s ON CONFLICT DO NOTHING;
        """, contactos_data)

        # ------------------------------------------------------------------
        # MODULO 4: INTERACCION DEL USUARIO
        # ------------------------------------------------------------------
        print("4/8 Poblando Módulo 4: Favoritos, Comparaciones y Reportes Generados...")
        
        favoritos_data = []
        used_fav_zonas = set()
        used_fav_props = set()

        for _ in range(120):
            u_id = random.choice(usuarios_ids)
            es_zona = random.choice([True, False])
            
            if es_zona:
                z_id = random.choice(zona_ids)
                if (u_id, z_id) not in used_fav_zonas:
                    used_fav_zonas.add((u_id, z_id))
                    favoritos_data.append((u_id, z_id, None))
            else:
                p_id = random.choice(propiedad_ids)
                if (u_id, p_id) not in used_fav_props:
                    used_fav_props.add((u_id, p_id))
                    favoritos_data.append((u_id, None, p_id))

        execute_values(cur, """
            INSERT INTO favoritos (usuario_id, zona_id, propiedad_id)
            VALUES %s ON CONFLICT DO NOTHING;
        """, favoritos_data)

        comparaciones_data = [
            (random.choice(usuarios_ids), f"Análisis Comparativo - {fake.word().capitalize()}")
            for _ in range(50)
        ]
        cur.executemany("INSERT INTO comparaciones (usuario_id, nombre_comparacion) VALUES (%s, %s);", comparaciones_data)
        conn.commit()

        cur.execute("SELECT comparacion_id FROM comparaciones;")
        comparacion_ids = [row[0] for row in cur.fetchall()]

        detalle_comp_data = []
        for c_id in comparacion_ids:
            zonas_seleccionadas = random.sample(zona_ids, k=random.randint(2, 4))
            for z_id in zonas_seleccionadas:
                detalle_comp_data.append((c_id, z_id))

        execute_values(cur, "INSERT INTO detalle_comparaciones (comparacion_id, zona_id) VALUES %s ON CONFLICT DO NOTHING;", detalle_comp_data)

        reportes_data = [
            (random.choice(usuarios_ids), random.choice(zona_ids), f"Reporte Urbano - {fake.street_name()}")
            for _ in range(60)
        ]
        execute_values(cur, "INSERT INTO reportes_generados (usuario_id, zona_id, titulo) VALUES %s ON CONFLICT DO NOTHING;", reportes_data)

        # ------------------------------------------------------------------
        # MODULO 5: SERVICIOS URBANOS
        # ------------------------------------------------------------------
        print("5/8 Poblando Módulo 5: Escuelas, Hospitales, Parques y Transporte Público...")
        
        escuelas_data = [(random.choice(zona_ids), f"Instituto {fake.company()}") for _ in range(40)]
        hospitales_data = [(random.choice(zona_ids), f"Hospital General {fake.street_name()}") for _ in range(25)]
        parques_data = [(random.choice(zona_ids), f"Parque {fake.street_name()}") for _ in range(35)]
        transporte_data = [(random.choice(zona_ids), f"Estación {fake.street_name()}") for _ in range(45)]

        execute_values(cur, "INSERT INTO escuelas (zona_id, nombre) VALUES %s ON CONFLICT DO NOTHING;", escuelas_data)
        execute_values(cur, "INSERT INTO hospitales (zona_id, nombre) VALUES %s ON CONFLICT DO NOTHING;", hospitales_data)
        execute_values(cur, "INSERT INTO parques (zona_id, nombre) VALUES %s ON CONFLICT DO NOTHING;", parques_data)
        execute_values(cur, "INSERT INTO transporte_publico (zona_id, nombre) VALUES %s ON CONFLICT DO NOTHING;", transporte_data)

        # ------------------------------------------------------------------
        # MODULO 6: SUSCRIPCIONES Y PAGOS
        # ------------------------------------------------------------------
        print("6/8 Poblando Módulo 6: Planes, Suscripciones, Pagos e Historial...")
        
        planes_data = [
            ("Gratuito", 0.00),
            ("Pro Agente", 599.00),
            ("Enterprise Analytics", 2499.00)
        ]
        cur.executemany("INSERT INTO planes (nombre, precio_mensual) VALUES (%s, %s) ON CONFLICT (nombre) DO NOTHING;", planes_data)
        conn.commit()

        cur.execute("SELECT plan_id, precio_mensual FROM planes;")
        planes_info = cur.fetchall()
        planes_dict = {p[0]: p[1] for p in planes_info}

        suscripciones_data = [
            (u_id, random.choice(list(planes_dict.keys())), random.choice(['Activa', 'Cancelada', 'Vencida']))
            for u_id in random.sample(usuarios_ids, min(75, len(usuarios_ids)))
        ]
        cur.executemany("INSERT INTO suscripciones (usuario_id, plan_id, estado) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING;", suscripciones_data)
        conn.commit()

        cur.execute("SELECT suscripcion_id, plan_id FROM suscripciones;")
        suscripciones_info = cur.fetchall()

        pagos_data = []
        for s_id, p_id in suscripciones_info:
            precio = planes_dict[p_id]
            if precio > 0:
                for _ in range(random.randint(1, 3)):
                    pagos_data.append((s_id, precio))

        cur.executemany("INSERT INTO pagos (suscripcion_id, monto) VALUES (%s, %s) ON CONFLICT DO NOTHING;", pagos_data)
        conn.commit()

        cur.execute("SELECT pago_id FROM pagos;")
        pago_ids = [row[0] for row in cur.fetchall()]

        historial_pagos_data = [
            (p_id, f"https://billing.urvalue.com/invoices/INV-{p_id:06d}.pdf")
            for p_id in pago_ids
        ]
        execute_values(cur, "INSERT INTO historial_pagos (pago_id, factura_url) VALUES %s ON CONFLICT DO NOTHING;", historial_pagos_data)

        # ------------------------------------------------------------------
        # MODULO 7: NOTIFICACIONES
        # ------------------------------------------------------------------
        print("7/8 Poblando Módulo 7: Notificaciones, Preferencias y Estadísticas...")
        
        notif_data = [
            (random.choice(usuarios_ids), f"Alerta de zona: {fake.sentence(nb_words=5)}")
            for _ in range(120)
        ]
        cur.executemany("INSERT INTO notificaciones (usuario_id, titulo) VALUES (%s, %s);", notif_data)
        conn.commit()

        cur.execute("SELECT notificacion_id FROM notificaciones;")
        notif_ids = [row[0] for row in cur.fetchall()]

        est_notif_data = [(n_id,) for n_id in random.sample(notif_ids, min(85, len(notif_ids)))]
        cur.executemany("INSERT INTO estadisticas_notificaciones (notificacion_id) VALUES (%s) ON CONFLICT DO NOTHING;", est_notif_data)

        pref_notif_data = [(u_id, random.choice([True, False])) for u_id in usuarios_ids]
        execute_values(cur, "INSERT INTO preferencias_notificacion (usuario_id, notificar_email) VALUES %s ON CONFLICT (usuario_id) DO NOTHING;", pref_notif_data)

        # ------------------------------------------------------------------
        # MODULO 8: AUDITORIA Y SEGURIDAD
        # ------------------------------------------------------------------
        print("8/8 Poblando Módulo 8: Eventos de Auditoría y Actualizaciones de Datos...")
        
        acciones = ['USER_LOGIN', 'UPDATE_PROFILE', 'GENERATE_REPORT', 'VIEW_PROPERTY_DETAILS', 'FILTER_ZONES']
        eventos_data = [
            (random.choice(usuarios_ids), random.choice(acciones))
            for _ in range(150)
        ]
        execute_values(cur, "INSERT INTO eventos_auditoria (usuario_id, accion) VALUES %s ON CONFLICT DO NOTHING;", eventos_data)

        fuentes = ['INEGI_API_2024', 'CATASTRO_ESTATAL', 'PROFECO_DATA', 'SISTEMA_INTERNAL_JOB']
        actualizaciones_data = [
            (random.choice(usuarios_ids), random.choice(fuentes))
            for _ in range(100)
        ]
        execute_values(cur, "INSERT INTO actualizaciones_datos (usuario_id, fuente_datos) VALUES %s ON CONFLICT DO NOTHING;", actualizaciones_data)

        conn.commit()
        print("\n¡Sembrado completado exitosamente para las 30 tablas!")

    except Exception as e:
        conn.rollback()
        print(f"\nError durante el seeding: {e}")
    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    main()