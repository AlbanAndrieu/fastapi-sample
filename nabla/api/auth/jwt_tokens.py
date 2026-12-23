from datetime import datetime, timedelta

import jwt
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher
from pydantic import BaseModel

from nabla.config_settings import get_settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")

# pwdlib (comme fastapi-users) : passlib 1.7.4 casse avec bcrypt 5. Argon2 pour les
# nouveaux hachages, bcrypt conservé pour vérifier les hachages existants.
pwd_context = PasswordHash((Argon2Hasher(), BcryptHasher()))

ACCESS_TOKEN_SECRET_KEY = get_settings().oauth_token_secret
ACCESS_TOKEN_ALGORITHM = "HS256"  # noqa: S105  # nosec B105


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    email: str
    permissions: str = "user"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password):
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta=None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, ACCESS_TOKEN_SECRET_KEY.get_secret_value(), algorithm=ACCESS_TOKEN_ALGORITHM)


def is_authenticated(user, password: str) -> bool:
    if not user or not user.hashed_password:
        return False
    if not verify_password(password, user.hashed_password):
        return False
    return True


def decode_jwt(token: str) -> dict:
    return jwt.decode(token, ACCESS_TOKEN_SECRET_KEY.get_secret_value(), algorithms=[ACCESS_TOKEN_ALGORITHM])
