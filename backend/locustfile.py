"""
Locust load test for the food delivery backend.

Usage:
    locust -f locustfile.py --headless -u 500 -r 50 -t 60s --host http://localhost:8000

Targets:
    - 500 concurrent users
    - All order endpoints must respond under 500ms p95
"""
import json
import logging
import random
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from locust import HttpUser, between, task

logger = logging.getLogger(__name__)

# Status codes that are acceptable during load testing (not server errors)
ACCEPTABLE_STATUS_CODES = {200, 201, 400, 401, 403, 404}


def validate_response(response, endpoint_name):
    """Validate response status code and log unexpected 500s."""
    if response.status_code not in ACCEPTABLE_STATUS_CODES:
        logger.error(
            "Unexpected status %d on %s: %s",
            response.status_code,
            endpoint_name,
            response.text[:200],
        )


class FoodDeliveryUser(HttpUser):
    """Simulates a customer using the food delivery platform."""
    wait_time = between(1, 5)
    access_token = None
    refresh_token = None
    user_id = None

    def on_start(self):
        """Register and login to get JWT tokens."""
        self.client.verify = False
        username = f"loadtest_{random.randint(100000, 999999)}"
        password = "SecureLoadTest123!"

        # Register
        register_resp = self.client.post("/api/v1/auth/register/", json={
            "username": username,
            "email": f"{username}@loadtest.com",
            "password": password,
            "password_confirm": password,
            "phone": f"+1{random.randint(1000000000, 9999999999)}",
            "role": "customer",
        })

        if register_resp.status_code == 201:
            data = register_resp.json()
            self.access_token = data["data"]["tokens"]["access"]
            self.refresh_token = data["data"]["tokens"]["refresh"]
        else:
            # Fallback: login
            login_resp = self.client.post("/api/v1/auth/login/", json={
                "username": username,
                "password": password,
            })
            if login_resp.status_code == 200:
                data = login_resp.json()
                self.access_token = data["data"]["tokens"]["access"]
                self.refresh_token = data["data"]["tokens"]["refresh"]

    @property
    def auth_headers(self):
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}

    # --- Auth Endpoints ---

    @task(3)
    def get_me(self):
        """GET /api/v1/auth/me/"""
        resp = self.client.get("/api/v1/auth/me/", headers=self.auth_headers, name="/api/v1/auth/me/")
        validate_response(resp, "/api/v1/auth/me/")

    @task(1)
    def refresh_token_endpoint(self):
        """POST /api/v1/auth/refresh/"""
        if self.refresh_token:
            resp = self.client.post("/api/v1/auth/refresh/", json={
                "refresh": self.refresh_token,
            }, name="/api/v1/auth/refresh/")
            validate_response(resp, "/api/v1/auth/refresh/")

    # --- Restaurant Endpoints ---

    @task(5)
    def list_restaurants(self):
        """GET /api/v1/restaurants/"""
        resp = self.client.get("/api/v1/restaurants/", headers=self.auth_headers, name="/api/v1/restaurants/")
        validate_response(resp, "/api/v1/restaurants/")

    @task(3)
    def list_restaurants_with_filters(self):
        """GET /api/v1/restaurants/?lat=&lng=&radius="""
        resp = self.client.get(
            "/api/v1/restaurants/?lat=37.87&lng=32.49&radius=10",
            headers=self.auth_headers,
            name="/api/v1/restaurants/?geo",
        )
        validate_response(resp, "/api/v1/restaurants/?geo")

    @task(2)
    def list_restaurants_cuisine_filter(self):
        """GET /api/v1/restaurants/?cuisine="""
        cuisines = ["Burger", "Pizza", "Turkish", "Italian", "Chinese"]
        resp = self.client.get(
            f"/api/v1/restaurants/?cuisine={random.choice(cuisines)}",
            headers=self.auth_headers,
            name="/api/v1/restaurants/?cuisine",
        )
        validate_response(resp, "/api/v1/restaurants/?cuisine")

    @task(2)
    def get_restaurant_detail(self):
        """GET /api/v1/restaurants/1/"""
        resp = self.client.get(
            "/api/v1/restaurants/1/",
            headers=self.auth_headers,
            name="/api/v1/restaurants/[id]/",
        )
        validate_response(resp, "/api/v1/restaurants/[id]/")

    @task(3)
    def get_restaurant_menu(self):
        """GET /api/v1/restaurants/1/menu/"""
        resp = self.client.get(
            "/api/v1/restaurants/1/menu/",
            headers=self.auth_headers,
            name="/api/v1/restaurants/[id]/menu/",
        )
        validate_response(resp, "/api/v1/restaurants/[id]/menu/")

    # --- Cart Endpoints ---

    @task(2)
    def add_to_cart(self):
        """POST /api/v1/cart/items/"""
        resp = self.client.post(
            "/api/v1/cart/items/",
            json={
                "menu_item_id": random.randint(1, 10),
                "quantity": random.randint(1, 3),
            },
            headers=self.auth_headers,
            name="/api/v1/cart/items/",
        )
        validate_response(resp, "/api/v1/cart/items/")

    @task(2)
    def view_cart(self):
        """GET /api/v1/cart/"""
        resp = self.client.get(
            "/api/v1/cart/",
            headers=self.auth_headers,
            name="/api/v1/cart/",
        )
        validate_response(resp, "/api/v1/cart/")

    # --- Order Endpoints ---

    @task(4)
    def list_orders(self):
        """GET /api/v1/orders/"""
        resp = self.client.get("/api/v1/orders/", headers=self.auth_headers, name="/api/v1/orders/")
        validate_response(resp, "/api/v1/orders/")

    @task(2)
    def get_order_detail(self):
        """GET /api/v1/orders/1/"""
        resp = self.client.get(
            "/api/v1/orders/1/",
            headers=self.auth_headers,
            name="/api/v1/orders/[id]/",
        )
        validate_response(resp, "/api/v1/orders/[id]/")

    # --- Notification Endpoints ---

    @task(3)
    def list_notifications(self):
        """GET /api/v1/notifications/"""
        resp = self.client.get(
            "/api/v1/notifications/",
            headers=self.auth_headers,
            name="/api/v1/notifications/",
        )
        validate_response(resp, "/api/v1/notifications/")

    @task(2)
    def unread_count(self):
        """GET /api/v1/notifications/unread-count/"""
        resp = self.client.get(
            "/api/v1/notifications/unread-count/",
            headers=self.auth_headers,
            name="/api/v1/notifications/unread-count/",
        )
        validate_response(resp, "/api/v1/notifications/unread-count/")

    # --- Promotions Endpoints ---

    @task(1)
    def validate_coupon(self):
        """POST /api/v1/promotions/coupons/validate/"""
        resp = self.client.post(
            "/api/v1/promotions/coupons/validate/",
            json={"code": "WELCOME10"},
            headers=self.auth_headers,
            name="/api/v1/promotions/coupons/validate/",
        )
        validate_response(resp, "/api/v1/promotions/coupons/validate/")


class RestaurantOwnerUser(HttpUser):
    """Simulates a restaurant owner managing their dashboard."""
    wait_time = between(2, 8)
    access_token = None
    weight = 2  # Less common than customers

    def on_start(self):
        """Register as restaurant owner."""
        self.client.verify = False
        username = f"restaurant_{random.randint(100000, 999999)}"
        password = "SecureLoadTest123!"

        resp = self.client.post("/api/v1/auth/register/", json={
            "username": username,
            "email": f"{username}@loadtest.com",
            "password": password,
            "password_confirm": password,
            "phone": f"+2{random.randint(1000000000, 9999999999)}",
            "role": "restaurant",
        })

        if resp.status_code == 201:
            data = resp.json()
            self.access_token = data["data"]["tokens"]["access"]

    @property
    def auth_headers(self):
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}

    @task(5)
    def get_restaurant_orders(self):
        """GET /api/v1/restaurant/orders/"""
        resp = self.client.get(
            "/api/v1/restaurant/orders/",
            headers=self.auth_headers,
            name="/api/v1/restaurant/orders/",
        )
        validate_response(resp, "/api/v1/restaurant/orders/")

    @task(3)
    def get_me(self):
        """GET /api/v1/auth/me/"""
        resp = self.client.get("/api/v1/auth/me/", headers=self.auth_headers, name="/api/v1/auth/me/")
        validate_response(resp, "/api/v1/auth/me/")

    @task(2)
    def list_notifications(self):
        """GET /api/v1/notifications/"""
        resp = self.client.get(
            "/api/v1/notifications/",
            headers=self.auth_headers,
            name="/api/v1/notifications/",
        )
        validate_response(resp, "/api/v1/notifications/")


class DriverUser(HttpUser):
    """Simulates a delivery driver checking for available orders."""
    wait_time = between(1, 5)
    access_token = None
    weight = 1  # Least common user type

    def on_start(self):
        """Attempt to register as driver (will fail with 400 since driver registration is blocked)."""
        self.client.verify = False
        username = f"driver_{random.randint(100000, 999999)}"
        password = "SecureLoadTest123!"

        try:
            resp = self.client.post("/api/v1/auth/register/", json={
                "username": username,
                "email": f"{username}@loadtest.com",
                "password": password,
                "password_confirm": password,
                "phone": f"+3{random.randint(1000000000, 9999999999)}",
                "role": "driver",
            })

            if resp.status_code == 201:
                data = resp.json()
                self.access_token = data["data"]["tokens"]["access"]
            else:
                logger.info(
                    "Driver registration returned %d (expected — driver role blocked)",
                    resp.status_code,
                )
        except Exception as e:
            logger.warning("Driver on_start failed: %s", e)

    @property
    def auth_headers(self):
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}

    @task(5)
    def list_available_orders(self):
        """GET /api/v1/driver/orders/available/"""
        resp = self.client.get(
            "/api/v1/driver/orders/available/",
            headers=self.auth_headers,
            name="/api/v1/driver/orders/available/",
        )
        validate_response(resp, "/api/v1/driver/orders/available/")

    @task(3)
    def get_me(self):
        """GET /api/v1/auth/me/"""
        resp = self.client.get("/api/v1/auth/me/", headers=self.auth_headers, name="/api/v1/auth/me/")
        validate_response(resp, "/api/v1/auth/me/")

    @task(2)
    def list_notifications(self):
        """GET /api/v1/notifications/"""
        resp = self.client.get(
            "/api/v1/notifications/",
            headers=self.auth_headers,
            name="/api/v1/notifications/",
        )
        validate_response(resp, "/api/v1/notifications/")
