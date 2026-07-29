"""
Autenticación JWT para FastAPI
"""

import jwt
import logging
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from passlib.context import CryptContext
from pydantic import BaseModel
from conn.mongo_connection import get_mongo_collection

logger = logging.getLogger(__name__)

# Configuración
SECRET_KEY = "sensor-simulation-secret-key-2026"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440  # 24 horas

# Hash de contraseñas
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class TokenData(BaseModel):
    user_id: str
    username: str
    role: str


class User(BaseModel):
    username: str
    password: str


class UserInDB(BaseModel):
    username: str
    hashed_password: str
    role: str  # "admin" o "user"
    email: Optional[str] = None


def get_users_collection():
    """Obtiene colección de usuarios"""
    try:
        collection = get_mongo_collection()
        db = collection.database
        return db["users"]
    except Exception as e:
        logger.error(f"Error getting users collection: {e}")
        return None


def hash_password(password: str) -> str:
    """Hashea una contraseña"""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica una contraseña"""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Crea un JWT token"""
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_token(token: str) -> Optional[TokenData]:
    """Verifica un JWT token"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("user_id")
        username: str = payload.get("username")
        role: str = payload.get("role", "user")

        if user_id is None or username is None:
            return None

        return TokenData(user_id=user_id, username=username, role=role)
    except jwt.ExpiredSignatureError:
        logger.warning("Token expirado")
        return None
    except jwt.InvalidTokenError:
        logger.warning("Token inválido")
        return None


def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    """Autentica un usuario"""
    users_coll = get_users_collection()
    if users_coll is None:
        return None

    user = users_coll.find_one({"username": username})
    if not user:
        return None

    if not verify_password(password, user.get("hashed_password", "")):
        return None

    return {
        "user_id": str(user.get("_id")),
        "username": user.get("username"),
        "role": user.get("role", "user"),
    }


def create_default_users():
    """Crea usuarios por defecto si no existen"""
    users_coll = get_users_collection()
    if users_coll is None:
        return

    # Verificar si existen usuarios
    if users_coll.count_documents({}) > 0:
        logger.info("✓ Usuarios ya existen en MongoDB")
        return

    default_users = [
        {
            "username": "admin",
            "hashed_password": hash_password("admin123"),
            "role": "admin",
            "email": "admin@sensorsimulation.local",
        },
        {
            "username": "user",
            "hashed_password": hash_password("user123"),
            "role": "user",
            "email": "user@sensorsimulation.local",
        },
        {
            "username": "grafana-service",
            "hashed_password": hash_password("grafana-service-pass"),
            "role": "viewer",
            "email": "grafana@sensorsimulation.local",
        },
    ]

    users_coll.insert_many(default_users)
    logger.info("✓ Usuarios por defecto creados:")
    logger.info("  - admin / admin123 (role: admin)")
    logger.info("  - user / user123 (role: user)")
    logger.info("  - grafana-service / grafana-service-pass (role: viewer)")


def get_apikeys_collection():
    """Obtiene colección de API Keys"""
    try:
        collection = get_mongo_collection()
        db = collection.database
        return db["apikeys"]
    except Exception as e:
        logger.error(f"Error getting apikeys collection: {e}")
        return None


def generate_api_key(name: str, username: str) -> str:
    """Genera una nueva API Key"""
    apikeys_coll = get_apikeys_collection()
    if apikeys_coll is None:
        return None

    key = f"sk_{secrets.token_urlsafe(32)}"

    apikey_doc = {
        "key": key,
        "name": name,
        "username": username,
        "created_at": datetime.utcnow(),
        "last_used": None,
        "active": True,
    }

    result = apikeys_coll.insert_one(apikey_doc)
    logger.info(f"✓ API Key generada: {name} para {username}")
    return key


def validate_api_key(key: str) -> Optional[Dict[str, Any]]:
    """Valida una API Key y retorna información"""
    apikeys_coll = get_apikeys_collection()
    if apikeys_coll is None:
        return None

    apikey_doc = apikeys_coll.find_one({"key": key, "active": True})
    if not apikey_doc:
        return None

    apikeys_coll.update_one(
        {"_id": apikey_doc["_id"]},
        {"$set": {"last_used": datetime.utcnow()}}
    )

    return {
        "username": apikey_doc.get("username"),
        "name": apikey_doc.get("name"),
        "role": "viewer",
    }


def revoke_api_key(key: str) -> bool:
    """Revoca una API Key"""
    apikeys_coll = get_apikeys_collection()
    if apikeys_coll is None:
        return False

    result = apikeys_coll.update_one(
        {"key": key},
        {"$set": {"active": False}}
    )

    if result.modified_count > 0:
        logger.info(f"✓ API Key revocada")
        return True
    return False


def get_api_key_user_dep():
    """Factory para crear dependencia de API Key"""
    from fastapi import Depends, HTTPException, status, Header

    async def get_api_key_user(x_api_key: str = Header(None)) -> TokenData:
        """Valida API Key en endpoints protegidos"""
        if not x_api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API Key requerida",
            )

        apikey_info = validate_api_key(x_api_key)
        if not apikey_info:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API Key inválida o revocada",
            )

        return TokenData(
            user_id="service",
            username=apikey_info["username"],
            role=apikey_info["role"],
        )

    return get_api_key_user


# Dependencias para proteger endpoints
def get_current_user_dep():
    """Factory para crear dependencia de usuario actual"""
    from fastapi import Depends, HTTPException, status
    from fastapi.security import HTTPBearer

    security = HTTPBearer()

    async def get_current_user(credentials=Depends(security)) -> TokenData:
        """Valida JWT en endpoints protegidos"""
        token = credentials.credentials
        token_data = verify_token(token)

        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido o expirado",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return token_data

    return get_current_user


def get_admin_user_dep():
    """Factory para crear dependencia de admin"""
    from fastapi import Depends, HTTPException, status

    current_user_dep = get_current_user_dep()

    async def get_admin_user(current_user: TokenData = Depends(current_user_dep)) -> TokenData:
        """Valida que sea admin"""
        if current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Se requieren permisos de administrador",
            )
        return current_user

    return get_admin_user


# Crear instancias
get_current_user = get_current_user_dep()
get_admin_user = get_admin_user_dep()
get_api_key_user = get_api_key_user_dep()
