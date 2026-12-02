import os


class Config:
    SECRET_KEY = os.getenv("JWT_SECRET", "clave-desarrollo-cambiar")
    POSTGRES_URI = os.getenv("DATABASE_URL", "")
    MONGO_URI = os.getenv("MONGO_URI", "")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "zmg_analisis")
