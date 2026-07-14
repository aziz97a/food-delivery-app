import json
import time
import asyncio
import logging
import httpx
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from tracking.config import settings
from tracking.services.auth import verify_token, get_current_user_profile
from tracking.services.eta import estimate_eta
from tracking.services.redis_client import redis_client

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Tracking"])


async def verify_order_ownership(order_id: str, token: str) -> dict:
    """Query Django monolith to check if the user is authorized to track this order."""
    url = f"{settings.CORE_API_URL.rstrip('/')}/api/v1/orders/{order_id}/"
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers, timeout=5.0)
            if response.status_code == 200:
                response_data = response.json()
                if response_data.get("status") == "success":
                    return response_data.get("data", {})
            
            logger.warning(f"Django ownership verification failed with status {response.status_code} for order {order_id}")
            return {}
    except Exception as e:
        logger.error(f"Failed to verify order ownership with Django backend: {e}")
        return {}


@router.websocket("/ws/order/{order_id}")
async def order_tracking_websocket(websocket: WebSocket, order_id: str):
    """WS /ws/order/{order_id}?token=<access_token> — Stream location and status updates to customers.
    
    Validates token and order ownership, subscribes to Redis channels,
    computes live ETAs, and monitors signal-lost timeout thresholds.
    """
    token = websocket.query_params.get("token")
    if not token:
        logger.warning("WebSocket connection rejected: Missing token query parameter.")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Accept connection and run auth checks
    await websocket.accept()

    # 1. Local token decoding
    try:
        verify_token(token)
    except Exception:
        logger.warning("WebSocket connection rejected: Invalid JWT signature or expired.")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 2. Django check for order ownership & destination coordinates
    order_data = await verify_order_ownership(order_id, token)
    if not order_data:
        logger.warning(f"WebSocket connection rejected: User not authorized to track order {order_id}.")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Extract destination coordinates
    delivery_location = order_data.get("delivery_location", {})
    dest_lat = delivery_location.get("lat")
    dest_lng = delivery_location.get("lng")
    
    if dest_lat is None or dest_lng is None:
        logger.error(f"WebSocket connection aborted: Order detail response missing delivery coordinates.")
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return

    logger.info(f"WebSocket tracking established for Order #{order_id} (Customer destination: {dest_lat}, {dest_lng})")

    # 3. Subscribe to Redis channels
    pubsub = redis_client.client.pubsub()
    location_channel = f"order:{order_id}:location"
    status_channel = f"order:{order_id}:status"
    await pubsub.subscribe(location_channel, status_channel)

    # Background task to monitor client disconnects
    async def receive_handler():
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            logger.info(f"WebSocket client disconnected from tracking Order #{order_id}")

    receive_task = asyncio.create_task(receive_handler())
    
    last_location_time = time.time()
    signal_lost_sent = False

    try:
        # Loop reading pub/sub channels and forwarding to WS client
        while not receive_task.done():
            # Wait up to 1 second for a Redis message
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            
            if message:
                channel = message["channel"]
                try:
                    data = json.loads(message["data"])
                except Exception:
                    logger.error(f"Failed to parse message payload from channel {channel}")
                    continue

                if channel == location_channel:
                    last_location_time = time.time()
                    signal_lost_sent = False
                    
                    lat = data.get("lat")
                    lng = data.get("lng")
                    bearing = data.get("bearing", 0.0)
                    
                    # Compute dynamic ETA
                    eta_minutes = estimate_eta(lat, lng, dest_lat, dest_lng)
                    
                    await websocket.send_json({
                        "type": "location",
                        "lat": lat,
                        "lng": lng,
                        "bearing": bearing,
                        "eta_minutes": eta_minutes
                    })
                    
                elif channel == status_channel:
                    status_val = data.get("status")
                    await websocket.send_json({
                        "type": "status",
                        "status": status_val,
                        "message": f"Order status updated to {status_val}"
                    })
                    
                    # Close socket if order is delivered
                    if status_val == "delivered":
                        logger.info(f"Order #{order_id} has been delivered. Closing WebSocket stream.")
                        await asyncio.sleep(0.5)
                        break

            # Signal loss check (no location updates received for 15 seconds)
            if time.time() - last_location_time > 15.0 and not signal_lost_sent:
                logger.warning(f"No location update received for 15s. Sending signal_lost alert for Order #{order_id}")
                await websocket.send_json({
                    "type": "signal_lost"
                })
                signal_lost_sent = True

    except Exception as e:
        logger.error(f"Error in WebSocket tracking loop: {e}")
    finally:
        # Unsubscribe and clean up tasks
        receive_task.cancel()
        await pubsub.unsubscribe(location_channel, status_channel)
        try:
            await websocket.close()
        except Exception:
            pass
