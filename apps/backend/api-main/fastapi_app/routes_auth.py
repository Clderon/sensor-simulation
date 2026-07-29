"""
Endpoints de autenticación JWT
"""

from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer
from datetime import timedelta
from pydantic import BaseModel
from auth import (
    authenticate_user,
    create_access_token,
    verify_token,
    create_default_users,
    TokenData,
    ACCESS_TOKEN_EXPIRE_MINUTES,
    hash_password,
    verify_password,
    get_users_collection,
    generate_api_key,
    revoke_api_key,
    get_apikeys_collection,
)
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Authentication"])
security = HTTPBearer()


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    user: dict


@router.on_event("startup")
async def startup_event():
    """Crea usuarios por defecto al iniciar"""
    create_default_users()


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Login de Usuario",
    description="Autentica un usuario y devuelve un JWT token válido por 24 horas. "
                "Usuarios predefinidos: admin/admin123 (admin) y user/user123 (user)",
    tags=["Authentication"]
)
def login(credentials: LoginRequest):
    """Login endpoint"""
    user = authenticate_user(credentials.username, credentials.password)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña inválidos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={
            "user_id": user["user_id"],
            "username": user["username"],
            "role": user["role"],
        },
        expires_delta=access_token_expires,
    )

    logger.info(f"✓ Login exitoso: {user['username']} ({user['role']})")

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "username": user["username"],
            "role": user["role"],
        },
    }


@router.get(
    "/verify",
    summary="Verificar Token",
    description="Verifica si un token JWT es válido y devuelve la información del usuario autenticado"
)
def verify(credentials=Depends(HTTPBearer())):
    """Verifica token JWT"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
        )

    return {
        "valid": True,
        "user": {
            "username": token_data.username,
            "role": token_data.role,
        },
    }


@router.post(
    "/logout",
    summary="Logout",
    description="Endpoint informativo para logout. JWT es stateless, debe descartar el token en el cliente"
)
def logout(credentials=Depends(HTTPBearer())):
    """Logout endpoint"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido")

    logger.info(f"✓ Logout: {token_data.username}")

    return {
        "message": "Logout exitoso. Descarta el token en el cliente.",
        "user": token_data.username,
    }


@router.get(
    "/me",
    summary="Usuario Actual",
    description="Obtiene la información del usuario autenticado actual (ID, nombre de usuario, rol)"
)
def get_current_user_info(credentials=Depends(HTTPBearer())):
    """Obtiene usuario actual"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
        )

    return {
        "user_id": token_data.user_id,
        "username": token_data.username,
        "role": token_data.role,
    }


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class ResetPasswordRequest(BaseModel):
    username: str
    new_password: str


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: str = "user"
    email: str = None


@router.post(
    "/change-password",
    summary="Cambiar Contraseña",
    description="Permite al usuario actual cambiar su contraseña. Requiere contraseña actual."
)
def change_password(
    data: ChangePasswordRequest,
    credentials=Depends(HTTPBearer())
):
    """Cambiar contraseña del usuario"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
        )

    users_coll = get_users_collection()
    if users_coll is None:
        raise HTTPException(status_code=503, detail="Base de datos no disponible")

    # Verificar contraseña actual
    user = users_coll.find_one({"username": token_data.username})
    if not user or not verify_password(data.current_password, user.get("hashed_password", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Contraseña actual incorrecta",
        )

    # Actualizar contraseña
    new_hashed = hash_password(data.new_password)
    users_coll.update_one(
        {"username": token_data.username},
        {"$set": {"hashed_password": new_hashed}}
    )

    logger.info(f"✓ Contraseña cambiada: {token_data.username}")
    return {"message": "Contraseña actualizada exitosamente"}


@router.post(
    "/reset-password",
    summary="Resetear Contraseña (Admin)",
    description="Permite al admin resetear la contraseña de otro usuario. **Solo para admin**"
)
def reset_password(
    data: ResetPasswordRequest,
    credentials=Depends(HTTPBearer())
):
    """Resetear contraseña de usuario (solo admin)"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data or token_data.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador",
        )

    users_coll = get_users_collection()
    if users_coll is None:
        raise HTTPException(status_code=503, detail="Base de datos no disponible")

    # Verificar que el usuario existe
    user = users_coll.find_one({"username": data.username})
    if not user:
        raise HTTPException(status_code=404, detail=f"Usuario {data.username} no existe")

    # Actualizar contraseña
    new_hashed = hash_password(data.new_password)
    users_coll.update_one(
        {"username": data.username},
        {"$set": {"hashed_password": new_hashed}}
    )

    logger.info(f"✓ Contraseña reseteada por admin: {data.username}")
    return {"message": f"Contraseña de {data.username} actualizada"}


@router.post(
    "/refresh",
    summary="Renovar Token",
    description="Genera un nuevo token JWT renovado usando el token actual. Útil para mantener sesiones largas."
)
def refresh_token(credentials=Depends(HTTPBearer())):
    """Renovar token JWT"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
        )

    # Generar nuevo token
    new_token = create_access_token(
        data={
            "user_id": token_data.user_id,
            "username": token_data.username,
            "role": token_data.role,
        }
    )

    logger.info(f"✓ Token renovado: {token_data.username}")
    return {
        "access_token": new_token,
        "token_type": "bearer",
    }


@router.get(
    "/users",
    summary="Listar Usuarios",
    description="Retorna lista de todos los usuarios registrados. **Solo para admin**"
)
def list_users(credentials=Depends(HTTPBearer())):
    """Listar usuarios (solo admin)"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data or token_data.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador",
        )

    users_coll = get_users_collection()
    if users_coll is None:
        raise HTTPException(status_code=503, detail="Base de datos no disponible")

    users = list(users_coll.find({}, {"hashed_password": 0}))
    for user in users:
        user["_id"] = str(user["_id"])

    return {
        "users": users,
        "total": len(users),
    }


@router.post(
    "/users",
    summary="Crear Nuevo Usuario",
    description="Crea un nuevo usuario en el sistema. **Solo para admin**"
)
def create_user(
    data: CreateUserRequest,
    credentials=Depends(HTTPBearer())
):
    """Crear nuevo usuario (solo admin)"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data or token_data.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador",
        )

    users_coll = get_users_collection()
    if users_coll is None:
        raise HTTPException(status_code=503, detail="Base de datos no disponible")

    # Verificar que el usuario no existe
    if users_coll.find_one({"username": data.username}):
        raise HTTPException(
            status_code=400,
            detail=f"Usuario {data.username} ya existe",
        )

    # Crear usuario
    new_user = {
        "username": data.username,
        "hashed_password": hash_password(data.password),
        "role": data.role,
        "email": data.email,
    }

    result = users_coll.insert_one(new_user)

    logger.info(f"✓ Nuevo usuario creado: {data.username} (role: {data.role})")
    return {
        "user_id": str(result.inserted_id),
        "username": data.username,
        "role": data.role,
        "message": "Usuario creado exitosamente",
    }


class APIKeyRequest(BaseModel):
    name: str
    username: str = None


@router.post(
    "/apikeys",
    summary="Generar API Key",
    description="Crea una nueva API Key para acceso de servicios (ej: Grafana). **Solo para admin**"
)
def create_apikey(
    data: APIKeyRequest,
    credentials=Depends(HTTPBearer())
):
    """Crear nueva API Key (solo admin)"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data or token_data.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador",
        )

    if not data.username:
        data.username = "grafana-service"

    new_key = generate_api_key(data.name, data.username)
    if not new_key:
        raise HTTPException(status_code=503, detail="Error al generar API Key")

    return {
        "api_key": new_key,
        "name": data.name,
        "username": data.username,
        "message": "API Key generada. Guárdala en un lugar seguro (no se puede recuperar)",
    }


@router.get(
    "/apikeys",
    summary="Listar API Keys",
    description="Retorna lista de todas las API Keys registradas. **Solo para admin**"
)
def list_apikeys(credentials=Depends(HTTPBearer())):
    """Listar API Keys (solo admin)"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data or token_data.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador",
        )

    apikeys_coll = get_apikeys_collection()
    if apikeys_coll is None:
        raise HTTPException(status_code=503, detail="Base de datos no disponible")

    keys = list(apikeys_coll.find({}, {"key": 0}))
    for key in keys:
        key["_id"] = str(key["_id"])
        if key.get("created_at"):
            key["created_at"] = key["created_at"].isoformat()
        if key.get("last_used"):
            key["last_used"] = key["last_used"].isoformat()

    return {
        "keys": keys,
        "total": len(keys),
    }


@router.delete(
    "/apikeys/{key_id}",
    summary="Revocar API Key",
    description="Revoca una API Key para desactivarla. **Solo para admin**"
)
def delete_apikey(
    key_id: str,
    credentials=Depends(HTTPBearer())
):
    """Revocar API Key (solo admin)"""
    token = credentials.credentials
    token_data = verify_token(token)

    if not token_data or token_data.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador",
        )

    if revoke_api_key(key_id):
        return {"message": "API Key revocada exitosamente"}
    else:
        raise HTTPException(status_code=404, detail="API Key no encontrada")
