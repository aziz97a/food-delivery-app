import json
import time
import logging
import secrets
from fastapi import APIRouter, Header, HTTPException, status

from tracking.config import settings
from tracking.schemas import StatusEvent
from tracking.services.redis_client import redis_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal", tags=["Internal"])


@router.post("/status", status_code=status.HTTP_200_OK)
async def post_internal_status(
    payload: StatusEvent,
    x_internal_token: str | None = Header(default=None),
):
    """POST /internal/status — Ingests order status events and broadcasts to subscribers.
    
    This is called when status changes occur to publish details to the Redis channel.
    """
    if not settings.INTERNAL_SERVICE_TOKEN:
        logger.critical('INTERNAL_SERVICE_TOKEN is not configured.')
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail='Internal event authentication is not configured.',
        )
    if not x_internal_token or not secrets.compare_digest(
        x_internal_token, settings.INTERNAL_SERVICE_TOKEN
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Invalid internal service token.',
        )

    channel = f"order:{payload.order_id}:status"
    
    message = {
        "status": payload.status,
        "message": payload.message or f"Order status updated to {payload.status}",
        "ts": time.time()
    }
    
    try:
        subscriber_count = await redis_client.client.publish(channel, json.dumps(message))
        logger.info(f"Internal status event received for Order #{payload.order_id} -> {payload.status}. Broadcasted to {subscriber_count} subscribers.")
        return {"status": "success", "message": "Status updated.", "subscribers": subscriber_count}
    except Exception as e:
        logger.error(f"Failed to publish internal status update: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to publish status update."
        )
