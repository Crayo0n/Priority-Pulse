import os
import time
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from werkzeug.utils import secure_filename

from app.api.deps import obtener_usuario_actual, validar_api_key
from app.core.config import settings
from app.core.limiter import limiter
from app.core.security import crear_access_token, obtener_password_hash, verificar_password
from app.crud import crud_usuario
from app.db.database import get_db
from app.models.usuario import Usuario
from app.schemas.usuario import (
    GoogleLoginRequest,
    GoogleRegisterRequest,
    LoginRequest,
    LoginResponse,
    UsuarioCreate,
    UsuarioPasswordUpdate,
    UsuarioResponse,
    UsuarioUpdate,
)

router = APIRouter()

ALLOWED_AVATAR_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
ALLOWED_AVATAR_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_AVATAR_BYTES = 5 * 1024 * 1024


@router.post("/login", response_model=LoginResponse, summary="Autenticación de usuario")
@limiter.limit("5/minute")
def login(
    request: Request,
    payload: LoginRequest,
    api_key_valida: bool = Depends(validar_api_key),
    db: Session = Depends(get_db)
):
    usuario = crud_usuario.autenticar_usuario(db, correo=payload.correo, password=payload.password)

    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas"
        )

    token = crear_access_token(
        usuario_id=usuario.id,
        rol=usuario.rol,
        nombre_usuario=usuario.nombre_usuario
    )

    return LoginResponse(
        id=usuario.id,
        nombre_usuario=usuario.nombre_usuario,
        correo=usuario.correo,
        rol=usuario.rol,
        xp_total=usuario.xp_total,
        foto_perfil=usuario.foto_perfil,
        access_token=token,
        token_type="bearer"
    )


@router.post("/login/admin", response_model=LoginResponse, summary="Autenticación de administrador")
@limiter.limit("5/minute")
def login_admin(
    request: Request,
    payload: LoginRequest,
    api_key_valida: bool = Depends(validar_api_key),
    db: Session = Depends(get_db)
):
    usuario = crud_usuario.autenticar_usuario(db, correo=payload.correo, password=payload.password)

    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas"
        )

    if usuario.rol != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso denegado. Se requieren privilegios de administrador."
        )

    token = crear_access_token(
        usuario_id=usuario.id,
        rol=usuario.rol,
        nombre_usuario=usuario.nombre_usuario
    )

    return LoginResponse(
        id=usuario.id,
        nombre_usuario=usuario.nombre_usuario,
        correo=usuario.correo,
        rol=usuario.rol,
        xp_total=usuario.xp_total,
        access_token=token,
        token_type="bearer"
    )


@router.post("/google", response_model=LoginResponse, summary="Autenticación con Google")
@limiter.limit("10/minute")
def google_login(
    request: Request,
    payload: GoogleLoginRequest,
    api_key_valida: bool = Depends(validar_api_key),
    db: Session = Depends(get_db)
):
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        # Verify Google ID token
        audience = settings.GOOGLE_CLIENT_ID or None
        id_info = id_token.verify_oauth2_token(
            payload.id_token, google_requests.Request(), audience=audience
        )
        correo = id_info.get("email")
        if not correo:
            raise HTTPException(status_code=400, detail="Token de Google no contiene email")
        nombre = id_info.get("name", correo.split("@")[0])

        usuario = crud_usuario.get_usuario_by_email(db, correo=correo)
        if not usuario:
            # En lugar de crearlo, devolvemos un 202 indicando que es usuario nuevo
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=202, content={
                "is_new_user": True,
                "email": correo,
                "google_name": nombre,
                "message": "Usuario nuevo, se requiere nametag."
            })

        token = crear_access_token(
            usuario_id=usuario.id,
            rol=usuario.rol,
            nombre_usuario=usuario.nombre_usuario
        )

        return LoginResponse(
            id=usuario.id,
            nombre_usuario=usuario.nombre_usuario,
            correo=usuario.correo,
            rol=usuario.rol,
            xp_total=usuario.xp_total,
            foto_perfil=usuario.foto_perfil,
            access_token=token,
            token_type="bearer"
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Token de Google inválido")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Error interno al autenticar con Google")


@router.post("/google/register", response_model=LoginResponse, summary="Finalizar registro con Google")
@limiter.limit("5/minute")
def google_register(
    request: Request,
    payload: GoogleRegisterRequest,
    api_key_valida: bool = Depends(validar_api_key),
    db: Session = Depends(get_db)
):
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        # Verify Google ID token
        audience = settings.GOOGLE_CLIENT_ID or None
        id_info = id_token.verify_oauth2_token(
            payload.id_token, google_requests.Request(), audience=audience
        )
        correo = id_info.get("email")
        nombre_completo = id_info.get("name")
        foto_perfil = id_info.get("picture")

        if not correo:
            raise HTTPException(status_code=400, detail="Token de Google no contiene email")

        # Check if username is taken
        usuario_existente = crud_usuario.get_usuario_by_username(db, username=payload.nombre_usuario)
        if usuario_existente:
            raise HTTPException(status_code=400, detail="El nombre de usuario ya está en uso.")

        # Check if email is somehow already taken between steps
        usuario_email = crud_usuario.get_usuario_by_email(db, correo=correo)
        if usuario_email:
            raise HTTPException(status_code=400, detail="El correo ya está registrado.")

        # Create user
        usuario_data = UsuarioCreate(
            nombre_usuario=payload.nombre_usuario,
            nombre=nombre_completo,
            foto_perfil=foto_perfil,
            correo=correo,
            password="google_oauth_user_no_password"
        )
        usuario = crud_usuario.crear_usuario(db=db, usuario=usuario_data, rol="user")

        token = crear_access_token(
            usuario_id=usuario.id,
            rol=usuario.rol,
            nombre_usuario=usuario.nombre_usuario
        )

        return LoginResponse(
            id=usuario.id,
            nombre_usuario=usuario.nombre_usuario,
            correo=usuario.correo,
            rol=usuario.rol,
            xp_total=usuario.xp_total,
            foto_perfil=usuario.foto_perfil,
            access_token=token,
            token_type="bearer"
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Token de Google inválido")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Error interno al registrar con Google")


@router.post("/", response_model=UsuarioResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def create_usuario(
    request: Request,
    usuario: UsuarioCreate,
    api_key_valida: bool = Depends(validar_api_key),
    db: Session = Depends(get_db)
):
    db_usuario = crud_usuario.get_usuario_by_email(db, correo=usuario.correo)
    if db_usuario:
        raise HTTPException(status_code=400, detail="El correo ya está registrado")
    usuario_existente = crud_usuario.get_usuario_by_username(db, username=usuario.nombre_usuario)
    if usuario_existente:
        raise HTTPException(status_code=400, detail="El nombre de usuario ya está en uso.")
    return crud_usuario.crear_usuario(db=db, usuario=usuario, rol="user")


@router.get("/", response_model=List[UsuarioResponse])
@limiter.limit("20/minute")
def read_usuarios(
    request: Request,
    skip: int = 0,
    limit: int = 100,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    if usuario_actual.rol != "admin":
        raise HTTPException(status_code=403, detail="Privilegios insuficientes")
    return crud_usuario.get_usuarios(db, skip=skip, limit=limit)


@router.get("/leaderboard", response_model=List[UsuarioResponse])
@limiter.limit("30/minute")
def get_leaderboard(
    request: Request,
    limit: int = 10,
    api_key_valida: bool = Depends(validar_api_key),
    db: Session = Depends(get_db)
):
    return crud_usuario.get_usuarios_by_xp(db, limit=limit)


@router.get("/{usuario_id}", response_model=UsuarioResponse)
@limiter.limit("30/minute")
def read_usuario(
    request: Request,
    usuario_id: int,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    db_usuario = crud_usuario.get_usuario(db, usuario_id=usuario_id)
    if db_usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return db_usuario


@router.put("/{usuario_id}", response_model=UsuarioResponse)
@limiter.limit("20/minute")
def update_usuario(
    request: Request,
    usuario_id: int,
    usuario_in: UsuarioUpdate,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    # IDOR/BOLA Protection
    if usuario_actual.id != usuario_id and usuario_actual.rol != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "Acceso denegado",
                "mensaje": "No puedes modificar datos de otro usuario"
            }
        )

    db_usuario = crud_usuario.get_usuario(db, usuario_id=usuario_id)
    if db_usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return crud_usuario.update_usuario(db=db, db_usuario=db_usuario, usuario_in=usuario_in)


@router.put("/{usuario_id}/password")
@limiter.limit("10/minute")
def update_password(
    request: Request,
    usuario_id: int,
    pw_data: UsuarioPasswordUpdate,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    # IDOR/BOLA Protection
    if usuario_actual.id != usuario_id and usuario_actual.rol != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "Acceso denegado",
                "mensaje": "No puedes modificar la contraseña de otro usuario"
            }
        )

    if len(pw_data.nueva_password) < 8:
        raise HTTPException(
            status_code=400,
            detail="La nueva contraseña debe tener al menos 8 caracteres"
        )

    db_usuario = crud_usuario.get_usuario(db, usuario_id=usuario_id)
    if not db_usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    if not verificar_password(pw_data.password_actual, db_usuario.password_hash):
        raise HTTPException(status_code=400, detail="Contraseña actual incorrecta")

    db_usuario.password_hash = obtener_password_hash(pw_data.nueva_password)
    db.commit()
    return {"msg": "Contraseña actualizada correctamente"}


@router.get("/{usuario_id}/is-oauth")
@limiter.limit("30/minute")
def is_oauth_user(
    request: Request,
    usuario_id: int,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    # IDOR/BOLA Protection
    if usuario_actual.id != usuario_id and usuario_actual.rol != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "Acceso denegado",
                "mensaje": "No puedes consultar este estado para otro usuario"
            }
        )

    db_usuario = crud_usuario.get_usuario(db, usuario_id=usuario_id)
    if not db_usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    is_oauth = verificar_password("google_oauth_user_no_password", db_usuario.password_hash)
    return {"is_oauth": is_oauth}


@router.post("/{usuario_id}/check-streak", response_model=UsuarioResponse)
@limiter.limit("30/minute")
def check_streak(
    request: Request,
    usuario_id: int,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    # IDOR/BOLA Protection
    if usuario_actual.id != usuario_id and usuario_actual.rol != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "Acceso denegado",
                "mensaje": "No puedes realizar esta accion en la cuenta de otro usuario"
            }
        )

    crud_usuario.verificar_y_resetear_racha(db, usuario_id=usuario_id)
    return crud_usuario.get_usuario(db, usuario_id=usuario_id)


@router.delete("/{usuario_id}", summary="Eliminar usuario (Admin)")
@limiter.limit("10/minute")
def delete_usuario(
    request: Request,
    usuario_id: int,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    if usuario_actual.rol != "admin" and usuario_actual.id != usuario_id:
        raise HTTPException(status_code=403, detail="Privilegios insuficientes para eliminar usuarios")

    db_usuario = crud_usuario.get_usuario(db, usuario_id=usuario_id)
    if not db_usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    db.delete(db_usuario)
    db.commit()
    return {"msg": "Usuario eliminado correctamente"}


class PushTokenRequest(BaseModel):
    token: str


@router.post("/push-token", summary="Guardar token de notificaciones Expo")
@limiter.limit("10/minute")
def save_push_token(
    request: Request,
    token_req: PushTokenRequest,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    usuario_actual.expo_push_token = token_req.token
    db.commit()
    return {"msg": "Token guardado exitosamente"}


class NotificationRequest(BaseModel):
    title: str
    body: str


@router.post("/test-notification", summary="Enviar notificación de prueba")
@limiter.limit("5/minute")
def send_test_notification(
    request: Request,
    notif_req: NotificationRequest,
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual)
):
    if not usuario_actual.expo_push_token:
        raise HTTPException(status_code=400, detail="Usuario no tiene un token de Expo configurado")

    import requests
    response = requests.post(
        "https://exp.host/--/api/v2/push/send",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json"
        },
        json={
            "to": usuario_actual.expo_push_token,
            "title": notif_req.title,
            "body": notif_req.body
        }
    )
    if response.status_code != 200:
        raise HTTPException(status_code=500, detail="Error al enviar notificación a Expo")

    return {"msg": "Notificación enviada", "expo_response": response.json()}


@router.post("/{usuario_id}/avatar", response_model=UsuarioResponse, summary="Subir foto de perfil")
@limiter.limit("10/minute")
def upload_avatar(
    request: Request,
    usuario_id: int,
    file: UploadFile = File(...),
    api_key_valida: bool = Depends(validar_api_key),
    usuario_actual: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    if usuario_actual.id != usuario_id and usuario_actual.rol != "admin":
        raise HTTPException(status_code=403, detail="No tienes permisos para modificar este usuario")

    db_usuario = crud_usuario.get_usuario(db, usuario_id=usuario_id)
    if not db_usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    if not file.filename:
        raise HTTPException(status_code=400, detail="No se proporcionó un archivo")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_AVATAR_EXTENSIONS or file.content_type not in ALLOWED_AVATAR_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Formato de imagen no permitido. Usa JPG, PNG, WEBP o GIF."
        )

    content = file.file.read(MAX_AVATAR_BYTES + 1)
    if len(content) > MAX_AVATAR_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="La imagen excede el tamaño máximo permitido de 5 MB."
        )

    # Guardar archivo en ruta compartida
    base_dir = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    )
    flask_upload_path = os.path.join(base_dir, "Flask", "static", "uploads")

    if os.path.exists(os.path.join(base_dir, "Flask")):
        upload_path = flask_upload_path
    else:
        # En Docker, /app/static/uploads está montado a Flask/static/uploads
        upload_path = "static/uploads"

    os.makedirs(upload_path, exist_ok=True)
    filename = secure_filename(f"{time.time()}_{file.filename}")
    file_path = os.path.join(upload_path, filename)

    with open(file_path, "wb") as f:
        f.write(content)

    # Actualizar BD
    foto_url = f"/static/uploads/{filename}"
    db_usuario.foto_perfil = foto_url
    db.commit()
    db.refresh(db_usuario)

    return db_usuario
