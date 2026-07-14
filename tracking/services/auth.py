import logging
import httpx
from jose import jwt, JWTError
from fastapi import HTTPException, Security, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from tracking.config import settings

logger = logging.getLogger(__name__)
security = HTTPBearer()


def verify_token(token: str) -> dict:
    """Validate and decode a JWT token locally using the shared secret."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        return payload
    except JWTError as e:
        logger.warning(f"Local JWT decoding failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user_profile(token: str) -> dict:
    """Pings Django monolith to fetch authenticated user profile details."""
    url = f"{settings.CORE_API_URL.rstrip('/')}/api/v1/auth/me/"
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers, timeout=5.0)
            if response.status_code == 200:
                response_data = response.json()
                if response_data.get("status") == "success":
                    return response_data.get("data", {})
            
            logger.warning(f"Django profile check failed with status {response.status_code}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User profile verification failed on backend.",
            )
    except httpx.RequestError as e:
        logger.error(f"Failed to communicate with Django auth system: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication server unavailable.",
        )


async def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security)) -> dict:
    """Dependency to extract user from Bearer token and check Django profile."""
    token = credentials.credentials
    # Locally verify signature and expiry
    verify_token(token)
    # Check session status/role with Django
    user = await get_current_user_profile(token)
    # Kept in-memory only for this request; used for object-level checks.
    user['_access_token'] = token
    return user


async def get_current_driver(user: dict = Depends(get_current_user)) -> dict:
    """Dependency restricting endpoint access to Driver accounts only."""
    if user.get("role") != "driver":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to driver accounts only.",
        )
    return user


async def verify_driver_order_assignment(order_id: str, token: str) -> bool:
    """Ask Django to enforce that this driver is assigned to the order."""
    url = f"{settings.CORE_API_URL.rstrip('/')}/api/v1/orders/{order_id}/"
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                url,
                headers={'Authorization': f'Bearer {token}'},
                timeout=5.0,
            )
    except httpx.RequestError as exc:
        logger.error('Could not verify driver order assignment: %s', exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail='Order authorization service is unavailable.',
        ) from exc
    return response.status_code == status.HTTP_200_OK
