from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

# 1. Definiendo la URL de conexion
DATABASE_URL = settings.DATABASE_URL

# 2. Creamos el motor de conexion (compatible con PostgreSQL y SQLite para pruebas)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)

# 3. Agregamos el gestor de sesiones
sesionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# 4. Base declarativa para modelos
Base = declarative_base()


# 5. Funcion para el manejo en session en los request
def get_db():
    db = sesionLocal()
    try:
        yield db
    finally:
        db.close()
