import os
from datetime import datetime, timedelta, timezone
from backend.seguridad import hashear_password, verificar_password, necesita_rehash
import jwt
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel, EmailStr

load_dotenv()

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])
JWT_SECRET = os.getenv("JWT_SECRET", "urvalue_clave_secreta_2026")
JWT_ALGORITHM = "HS256"

def get_pg():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "UrValue_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        cursor_factory=RealDictCursor
    )

class RegistroRequest(BaseModel):
    nombre: str
    apellido: str
    email: EmailStr
    password: str
    telefono: str | None = None
    rol_id: int | None = None

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

def verificar_token(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token no proporcionado o formato inválido")
    token = authorization.split(" ")[1]
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="El token ha expirado")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido")

@router.post("/register", status_code=201)
def registrar_usuario(datos: RegistroRequest):
    conn = get_pg()
    cur = conn.cursor()
    try:
        cur.execute("SELECT usuario_id FROM usuarios WHERE email = %s;", (datos.email,))
        if cur.fetchone():
            raise HTTPException(status_code=400, detail="El correo electrónico ya está registrado")

        rol_id = datos.rol_id
        if rol_id is None:
            cur.execute("SELECT rol_id FROM roles ORDER BY rol_id ASC LIMIT 1;")
            rol_row = cur.fetchone()
            if not rol_row:
                raise HTTPException(status_code=500, detail="No hay roles configurados en la tabla roles")
            rol_id = rol_row["rol_id"]

            password_hash = hashear_password(datos.password)

        cur.execute("""
            INSERT INTO usuarios (rol_id, nombre, apellido, email, password_hash, telefono)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING usuario_id, rol_id, nombre, apellido, email, fecha_creacion;
        """, (rol_id, datos.nombre, datos.apellido, datos.email, password_hash, datos.telefono))

        nuevo_usuario = cur.fetchone()
        conn.commit()
        return {"mensaje": "Usuario registrado exitosamente", "usuario": nuevo_usuario}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error al registrar: {str(e)}")
    finally:
        cur.close()
        conn.close()

@router.post("/login")
def iniciar_sesion(datos: LoginRequest):
    conn = get_pg()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT usuario_id, rol_id, nombre, apellido, email, password_hash, activo
            FROM usuarios
            WHERE email = %s;
        """, (datos.email,))
        usuario = cur.fetchone()

        if not usuario:
            raise HTTPException(status_code=401, detail="Credenciales incorrectas")
        if not usuario["activo"]:
            raise HTTPException(status_code=403, detail="La cuenta está desactivada")
        if not verificar_password(usuario["password_hash"], datos.password):
            raise HTTPException(status_code=401, detail="Credenciales incorrectas")
        if necesita_rehash(usuario["password_hash"]):
            cur.execute("UPDATE usuarios SET password_hash = %s WHERE usuario_id = %s;",
                        (hashear_password(datos.password), usuario["usuario_id"]))
            conn.commit()

        expiracion = datetime.now(timezone.utc) + timedelta(hours=4)
        token_payload = {
            "sub": str(usuario["usuario_id"]),
            "email": usuario["email"],
            "rol_id": usuario["rol_id"],
            "exp": expiracion
        }
        token = jwt.encode(token_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

        return {
            "mensaje": "Inicio de sesión exitoso",
            "access_token": token,
            "token_type": "bearer",
            "usuario": {
                "usuario_id": str(usuario["usuario_id"]),
                "nombre": usuario["nombre"],
                "apellido": usuario["apellido"],
                "email": usuario["email"],
                "rol_id": usuario["rol_id"]
            }
        }
    finally:
        cur.close()
        conn.close()

@router.get("/me")
def perfil_actual(usuario_token: dict = Depends(verificar_token)):
    return {"autenticado": True, "datos_token": usuario_token}
