import json
import time
import logging
from fastapi import APIRouter, Depends, HTTPException, status

from tracking.schemas import LocationUpdate
from tracking.services.auth import get_current_driver, verify_driver_order_assignment
from tracking.services.redis_client import redis_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/driver", tags=["Driver"])


@router.post("/location", status_code=status.HTTP_200_OK)
async def update_driver_location(
    payload: LocationUpdate,
    driver: dict = Depends(get_current_driver)
):
    """POST /driver/location — Receives high-frequency location pings from drivers.
    
    Verifies that the client is authenticated with a Driver profile,
    and publishes the event details to the active Redis channel bus.
    """
    if not await verify_driver_order_assignment(payload.order_id, driver['_access_token']):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='You are not assigned to this order.',
        )

    channel = f"order:{payload.order_id}:location"
    
    message = {
        "lat": payload.lat,
        "lng": payload.lng,
        "bearing": payload.bearing,
        "ts": time.time()
    }
    
    try:
        # Publish location to Redis
        subscriber_count = await redis_client.client.publish(channel, json.dumps(message))
        logger.info(f"Driver {driver.get('username')} published location to channel {channel}. Subscribed clients: {subscriber_count}")
        return {"status": "success", "message": "Location updated.", "subscribers": subscriber_count}
    except Exception as e:
        logger.error(f"Failed to publish location update to Redis: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to publish location update."
        )
