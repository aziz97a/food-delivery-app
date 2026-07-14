import json
import time
import asyncio
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
from jose import jwt

from tracking.main import app
from tracking.config import settings
from tracking.services.eta import estimate_eta
from tracking.services.redis_client import redis_client

client = TestClient(app)


# 1. Health check test
def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "service": "tracking"}


# 2. ETA calculation test
def test_eta_calculation():
    # Distance of approx 0.71 km -> at 30km/h (0.5km/min) should estimate to ~1 minute
    eta = estimate_eta(37.87, 32.49, 37.875, 32.495)
    assert eta == 1
    
    # Large distance: approx 11 km
    eta_far = estimate_eta(37.87, 32.49, 37.97, 32.49)
    assert eta_far == 22


# 3. JWT validation test
def test_jwt_validation():
    payload = {"user_id": 101, "role": "driver", "exp": int(time.time()) + 3600}
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
    
    from tracking.services.auth import verify_token
    decoded = verify_token(token)
    assert decoded["user_id"] == 101
    assert decoded["role"] == "driver"


# 4. Driver location POST endpoint tests
@patch("tracking.services.auth.get_current_user_profile")
@patch("tracking.services.redis_client.redis_client.client")
@patch("tracking.routers.driver.verify_driver_order_assignment", new_callable=AsyncMock)
def test_driver_location_success(mock_assignment, mock_redis_client, mock_get_profile):
    # Mock user profile response from Django
    mock_get_profile.return_value = {
        "id": 1,
        "username": "driver_test",
        "role": "driver"
    }
    
    # Mock Redis publish call
    mock_redis_client.publish = AsyncMock(return_value=1)
    mock_assignment.return_value = True
    
    # Generate a valid JWT token
    payload = {"user_id": 1, "role": "driver", "exp": int(time.time()) + 3600}
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
    
    location_payload = {
        "order_id": "123e4567-e89b-12d3-a456-426614174000",
        "lat": 37.87,
        "lng": 32.49,
        "bearing": 180.0
    }
    
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/driver/location", json=location_payload, headers=headers)
    
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    mock_redis_client.publish.assert_called_once()


@patch("tracking.services.auth.get_current_user_profile")
@patch("tracking.routers.driver.verify_driver_order_assignment", new_callable=AsyncMock)
def test_driver_location_rejects_unassigned_driver(mock_assignment, mock_get_profile):
    mock_get_profile.return_value = {"id": 1, "username": "driver_test", "role": "driver"}
    mock_assignment.return_value = False
    token = jwt.encode({"user_id": 1, "role": "driver", "exp": int(time.time()) + 3600}, settings.SECRET_KEY, algorithm="HS256")
    response = client.post(
        "/driver/location",
        json={"order_id": "123", "lat": 37.87, "lng": 32.49},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@patch("tracking.services.auth.get_current_user_profile")
def test_driver_location_forbidden_for_customer(mock_get_profile):
    mock_get_profile.return_value = {
        "id": 2,
        "username": "customer_test",
        "role": "customer"
    }
    
    payload = {"user_id": 2, "role": "customer", "exp": int(time.time()) + 3600}
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
    
    location_payload = {
        "order_id": "123e4567-e89b-12d3-a456-426614174000",
        "lat": 37.87,
        "lng": 32.49
    }
    
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/driver/location", json=location_payload, headers=headers)
    
    assert response.status_code == 403
    assert "restricted" in response.json()["detail"]


# 5. Internal status POST endpoint tests
@patch("tracking.services.redis_client.redis_client.client")
def test_internal_status_publish(mock_redis_client):
    mock_redis_client.publish = AsyncMock(return_value=1)
    
    payload = {
        "order_id": "123",
        "status": "ready",
        "message": "Order is ready for pickup"
    }
    
    with patch.object(settings, 'INTERNAL_SERVICE_TOKEN', 'internal-test-token'):
        response = client.post(
            "/internal/status", json=payload,
            headers={'X-Internal-Token': 'internal-test-token'},
        )
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    mock_redis_client.publish.assert_called_once()


def test_internal_status_rejects_missing_service_token():
    with patch.object(settings, 'INTERNAL_SERVICE_TOKEN', 'internal-test-token'):
        response = client.post('/internal/status', json={'order_id': '123', 'status': 'ready'})
    assert response.status_code == 403


# 6. WebSocket connection & stream test
class AsyncMockPubSub:
    """Mock pub/sub subscriber class returning location and status messages."""
    
    def __init__(self):
        self.messages = [
            {"channel": "order:123:location", "data": json.dumps({"lat": 37.87, "lng": 32.49, "bearing": 90.0})},
            {"channel": "order:123:status", "data": json.dumps({"status": "preparing"})},
            {"channel": "order:123:status", "data": json.dumps({"status": "delivered"})}
        ]
        self.idx = 0

    async def subscribe(self, *args, **kwargs):
        pass

    async def unsubscribe(self, *args, **kwargs):
        pass

    async def get_message(self, ignore_subscribe_messages=False, timeout=0.0):
        if self.idx < len(self.messages):
            msg = self.messages[self.idx]
            self.idx += 1
            return msg
        # Yield none to let loop process or sleep
        await asyncio.sleep(0.01)
        return None


@patch("tracking.routers.tracking.verify_order_ownership")
@patch("tracking.services.redis_client.redis_client.client")
def test_websocket_tracking_flow(mock_redis_client, mock_verify_ownership):
    # Mock ownership response showing delivery destination coordinates
    mock_verify_ownership.return_value = {
        "id": "123",
        "delivery_location": {
            "lat": 37.875,
            "lng": 32.495
        }
    }
    
    # Mock Redis pubsub object returning our mocked subscriber stream
    mock_pubsub = AsyncMockPubSub()
    mock_redis_client.pubsub = MagicMock(return_value=mock_pubsub)
    
    # Generate token
    payload = {"user_id": 1, "role": "customer", "exp": int(time.time()) + 3600}
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
    
    # Create test client and establish websocket connection
    with client.websocket_connect(f"/ws/order/123?token={token}") as websocket:
        # Check first message: location update + calculated ETA
        msg1 = websocket.receive_json()
        assert msg1["type"] == "location"
        assert msg1["lat"] == 37.87
        assert msg1["lng"] == 32.49
        assert msg1["eta_minutes"] == 1  # 0.71km / 0.5km/min = 1.4 -> 1 min
        
        # Check second message: status transition to preparing
        msg2 = websocket.receive_json()
        assert msg2["type"] == "status"
        assert msg2["status"] == "preparing"
        
        # Check third message: status transition to delivered (which triggers connection close)
        msg3 = websocket.receive_json()
        assert msg3["type"] == "status"
        assert msg3["status"] == "delivered"
