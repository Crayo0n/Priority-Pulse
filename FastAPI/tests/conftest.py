import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_TEMP_DIR = tempfile.TemporaryDirectory()
TEST_DB_PATH = os.path.join(_TEMP_DIR.name, "test_priority_pulse.db")

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["API_KEY"] = "test-api-key"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-pytest-only"
os.environ["JWT_ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "30"
os.environ["RATELIMIT_ENABLED"] = "false"
os.environ["AUTO_CREATE_TABLES"] = "true"

from app.core.limiter import limiter  # noqa: E402
from app.core.security import crear_access_token, obtener_password_hash  # noqa: E402
from app.db.database import Base, engine, sesionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.medalla import Medalla  # noqa: E402
from app.models.nivel import Nivel  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402

API_KEY = os.environ["API_KEY"]


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    limiter.enabled = False
    try:
        limiter._storage.reset()
    except Exception:
        pass

    db = sesionLocal()
    try:
        niveles = [
            Nivel(numero_nivel=1, nombre="Novato", xp_requerida=0, color_hex="#808080", icono="star"),
            Nivel(numero_nivel=2, nombre="Aprendiz", xp_requerida=100, color_hex="#cd7f32", icono="military_tech"),
            Nivel(numero_nivel=3, nombre="Iniciado", xp_requerida=300, color_hex="#c0c0c0", icono="shield"),
        ]
        medallas = [
            Medalla(
                nombre="Primer Paso",
                descripcion="Completaste tu primera tarea.",
                url_icono="emoji_events",
                tipo_trigger="tareas_completadas",
                valor_requerido=1,
            ),
            Medalla(
                nombre="Constancia",
                descripcion="Alcanzaste una racha de 3 días.",
                url_icono="local_fire_department",
                tipo_trigger="racha_dias",
                valor_requerido=3,
            ),
            Medalla(
                nombre="Socializador",
                descripcion="Agregaste a tu primer amigo.",
                url_icono="group",
                tipo_trigger="amigos_agregados",
                valor_requerido=1,
            ),
        ]
        db.add_all(niveles + medallas)
        db.commit()
    finally:
        db.close()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def api_headers():
    return {"x-api-key": API_KEY}


@pytest.fixture
def create_user_and_token():
    def _create(
        correo: str,
        nombre_usuario: str,
        password: str = "Password123!",
        rol: str = "user",
    ):
        db = sesionLocal()
        try:
            nivel_1 = db.query(Nivel).filter(Nivel.numero_nivel == 1).first()
            user = Usuario(
                nombre=nombre_usuario.title(),
                nombre_usuario=nombre_usuario,
                correo=correo,
                password_hash=obtener_password_hash(password),
                rol=rol,
                nivel_id=nivel_1.id if nivel_1 else None,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            token = crear_access_token(
                usuario_id=user.id,
                rol=user.rol,
                nombre_usuario=user.nombre_usuario,
            )
            headers = {"x-api-key": API_KEY, "Authorization": f"Bearer {token}"}
            return user.id, token, headers
        finally:
            db.close()

    return _create
