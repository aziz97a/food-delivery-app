# 🤖 Agent Build Prompt — Food Delivery Backend
**For use with Claude Code or any AI coding agent**

---

## YOUR ROLE

You are a senior backend engineer building a **production-grade food delivery application** from scratch. You write clean, tested, well-documented code. You do not cut corners. Every decision must be justified against production requirements — this is not a tutorial project or MVP.

You will follow this prompt and the attached SOP document (`food_delivery_backend_spec.docx`) as your single source of truth for architecture, models, API design, and business rules.

---

## PROJECT CONTEXT

A food delivery platform serving **Customers**, **Restaurant Owners**, and **Delivery Drivers**. The system is built as two cooperating backend services:

| Service | Framework | Port | Role |
|---|---|---|---|
| Core API | Django 5 + DRF | 8000 | Auth, orders, menus, payments, business logic |
| Tracking | FastAPI | 8001 | Real-time driver location via WebSockets |

Shared infrastructure: **PostgreSQL 15 + PostGIS**, **Redis 7**, **Cloudflare R2**, **Celery + Celery Beat**.

---

## ABSOLUTE RULES — NEVER VIOLATE THESE

1. **Custom User model must be created before the first migration.** If you run `makemigrations` before defining the custom User model, the entire auth system must be rebuilt from scratch.

2. **Never recalculate an order total after it is placed.** `OrderItem.unit_price` is a price snapshot taken at order creation time. It is immutable.

3. **Never put business logic inside views or serializers.** Views handle HTTP. Serializers handle validation and representation. Business logic lives in `services.py` inside each app.

4. **All secrets must come from environment variables.** No hardcoded credentials anywhere in the codebase. Use `django-environ`.

5. **Every model must have `created_at` and `updated_at` fields** via a shared `TimestampMixin` in `common/mixins.py`.

6. **Write tests as you build, not after.** Each feature is not complete until it has passing unit and integration tests.

7. **Never bypass DRF permission classes.** Every endpoint must explicitly declare its `permission_classes`.

8. **Payment amounts are always calculated server-side.** Never trust a total submitted by the client.

---

## TECH STACK — EXACT VERSIONS

```
# Django service
django>=5.0
djangorestframework>=3.15
djangorestframework-simplejwt>=5.3
django-filter>=24.0
django-cors-headers>=4.3
psycopg2-binary>=2.9
django-environ>=0.11
celery>=5.3
django-celery-beat>=2.6
redis>=5.0
stripe>=8.0
twilio>=8.0
firebase-admin>=6.0
boto3>=1.34
django-storages>=1.14
django-axes>=6.4
django-modeltranslation>=0.19
Pillow>=10.0
gunicorn>=21.0
sentry-sdk>=1.40
pytest>=8.0
pytest-django>=4.8
factory-boy>=3.3

# FastAPI tracking service
fastapi>=0.110
uvicorn[standard]>=0.27
redis[asyncio]>=5.0
python-jose[cryptography]>=3.3
pydantic>=2.6
httpx>=0.27
geopy>=2.4
pytest-asyncio>=0.23
```

---

## PROJECT STRUCTURE

Build exactly this structure — do not improvise:

```
food-delivery/
├── backend/                          # Django service
│   ├── core/
│   │   ├── settings/
│   │   │   ├── base.py
│   │   │   ├── development.py
│   │   │   └── production.py
│   │   ├── urls.py
│   │   ├── celery.py
│   │   └── wsgi.py
│   ├── apps/
│   │   ├── users/
│   │   ├── restaurants/
│   │   ├── orders/
│   │   ├── payments/
│   │   ├── drivers/
│   │   ├── reviews/
│   │   ├── promotions/
│   │   └── notifications/
│   ├── common/
│   │   ├── mixins.py
│   │   ├── permissions.py
│   │   ├── pagination.py
│   │   ├── exceptions.py
│   │   ├── middleware.py
│   │   └── utils.py
│   ├── manage.py
│   ├── requirements/
│   │   ├── base.txt
│   │   ├── development.txt
│   │   └── production.txt
│   └── pytest.ini
│
├── tracking/                         # FastAPI service
│   ├── main.py
│   ├── routers/
│   │   ├── driver.py
│   │   ├── tracking.py
│   │   └── internal.py
│   ├── services/
│   │   ├── redis_client.py
│   │   ├── auth.py
│   │   └── eta.py
│   ├── schemas.py
│   ├── config.py
│   └── requirements.txt
│
├── docker-compose.yml
├── docker-compose.prod.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## CODING STANDARDS

### Django Apps
Every app must contain these files minimum:
- `models.py` — data models only, no logic
- `serializers.py` — validation and representation only
- `views.py` — HTTP handling only, delegates to services
- `services.py` — all business logic
- `urls.py` — URL routing
- `tests/` directory with `test_models.py`, `test_views.py`, `test_services.py`

### API Response Envelope
**Every response must follow this structure — no exceptions:**

```python
# common/utils.py
def success_response(data, status=200):
    return Response({"status": "success", "data": data}, status=status)

def error_response(code, message, details=None, status=400):
    return Response({
        "status": "error",
        "code": code,
        "message": message,
        "details": details or {}
    }, status=status)
```

### Custom Exception Handler
```python
# common/exceptions.py
from rest_framework.views import exception_handler

def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        response.data = {
            "status": "error",
            "code": response.data.get("code", "ERROR"),
            "message": str(exc),
            "details": response.data
        }
    return response
```

### TimestampMixin (required on all models)
```python
# common/mixins.py
class TimestampMixin(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
```

### Permission Classes
```python
# common/permissions.py — build these before writing any views
class IsCustomer(BasePermission): ...
class IsRestaurant(BasePermission): ...
class IsDriver(BasePermission): ...
class IsRestaurantOwner(BasePermission):
    """Checks the user owns the specific restaurant being accessed."""
```

---

## BUILD ORDER — FOLLOW EXACTLY

Work phase by phase. Do not start Phase 2 until Phase 1 is complete and all its tests pass.

---

### PHASE 1 — Foundation
**Goal: working auth system with tests. Nothing else.**

**Step 1.1 — Project scaffold**
```bash
django-admin startproject core .
# Create all app directories listed in the structure above
# Do NOT run makemigrations yet
```

**Step 1.2 — Custom User model (MUST be before first migration)**
```python
# apps/users/models.py
class User(AbstractUser):
    ROLE_CHOICES = [
        ('customer', 'Customer'),
        ('restaurant', 'Restaurant'),
        ('driver', 'Driver'),
    ]
    role        = models.CharField(max_length=20, choices=ROLE_CHOICES)
    phone       = models.CharField(max_length=20, unique=True)
    avatar      = models.ImageField(upload_to='avatars/', null=True, blank=True)
    is_verified = models.BooleanField(default=False)

# settings/base.py
AUTH_USER_MODEL = 'users.User'
```

**Step 1.3 — Run first migration only after AUTH_USER_MODEL is set**

**Step 1.4 — JWT Auth endpoints**
Implement these using Simple JWT with token blacklisting:
- `POST /api/v1/auth/register/` — role field required
- `POST /api/v1/auth/login/` — returns access (15min) + refresh (7 days)
- `POST /api/v1/auth/refresh/`
- `POST /api/v1/auth/logout/` — blacklists refresh token
- `GET /api/v1/auth/me/`
- `PUT /api/v1/auth/me/`

**Step 1.5 — OTP phone verification**
- `POST /api/v1/auth/verify-phone/`
- `POST /api/v1/auth/resend-otp/`
- Use Twilio. Store OTP in Redis with 5-minute TTL. Maximum 3 attempts before lockout.

**Step 1.6 — Common layer**
Build `TimestampMixin`, `IsCustomer`, `IsRestaurant`, `IsDriver` permission classes, custom exception handler, and standard pagination (20 items per page).

**Step 1.7 — Phase 1 tests (must all pass)**
- Register with missing fields → 400
- Register duplicate phone → 400
- Login with wrong password → 401
- Access protected endpoint without token → 401
- Access protected endpoint with expired token → 401
- Logout then use refresh token → 401
- Customer token cannot access restaurant endpoint → 403

---

### PHASE 2 — Restaurant & Menu
**Goal: restaurants can be listed, filtered by location, and menus can be browsed.**

**Step 2.1 — Models**
```
RestaurantProfile, MenuCategory, MenuItem, MenuItemOption
```
All must inherit `TimestampMixin`. RestaurantProfile.location must be a `PointField` (PostGIS).

**Step 2.2 — django-modeltranslation setup**
Register `MenuItem` (name, description), `MenuCategory` (name), `RestaurantProfile` (name, description, address) in `apps/restaurants/translation.py` BEFORE the first restaurant migration. Languages: en (default), ar, tr.

**Step 2.3 — LanguageMiddleware**
Read `Accept-Language` header, activate Django translation, deactivate after response. Supported codes: en, ar, tr. Default: en.

**Step 2.4 — GeoDjango proximity filter**
`GET /api/v1/restaurants/?lat=37.87&lng=32.49&radius=5` — returns restaurants within `radius` km, ordered by distance. Use `ST_Distance` via GeoDjango's ORM.

**Step 2.5 — Restaurant CRUD (owner only)**
- `PUT/PATCH /api/v1/restaurants/me/`
- `POST/PATCH/DELETE /api/v1/restaurants/me/categories/`
- `POST/PATCH/DELETE /api/v1/restaurants/me/items/`

**Step 2.6 — Cloudflare R2 storage**
```python
# settings/production.py
DEFAULT_FILE_STORAGE   = 'storages.backends.s3boto3.S3Boto3Storage'
AWS_ACCESS_KEY_ID      = env('R2_ACCESS_KEY_ID')
AWS_SECRET_ACCESS_KEY  = env('R2_SECRET_ACCESS_KEY')
AWS_STORAGE_BUCKET_NAME= env('R2_BUCKET_NAME')
AWS_S3_REGION_NAME     = 'auto'
AWS_S3_ENDPOINT_URL    = f"https://{env('R2_ACCOUNT_ID')}.r2.cloudflarestorage.com"
AWS_S3_CUSTOM_DOMAIN   = env('R2_CUSTOM_DOMAIN', default=None)
AWS_QUERYSTRING_AUTH   = True
AWS_S3_SIGNATURE_VERSION = 's3v4'
AWS_DEFAULT_ACL        = None
```

---

### PHASE 3 — Cart & Orders
**Goal: customers can place orders, restaurants can manage them, drivers can accept.**

**Step 3.1 — Cart (Redis)**
Cart lives entirely in Redis. Key: `cart:{user_id}`. TTL: 24 hours.
```python
# apps/orders/cart.py
class CartService:
    def get_cart(self, user_id) -> dict
    def add_item(self, user_id, menu_item_id, quantity, options) -> dict
    def update_item(self, user_id, item_id, quantity) -> dict
    def remove_item(self, user_id, item_id) -> dict
    def clear(self, user_id) -> None
    def calculate_subtotal(self, user_id) -> Decimal
```
Raise `CART_RESTAURANT_MISMATCH` (409) if customer adds items from a second restaurant.

**Step 3.2 — Order models**
`Order`, `OrderItem`. The `status` field must use a `TextChoices` enum, not raw strings.

**Step 3.3 — Order creation service**
```python
# apps/orders/services.py
def create_order(customer, delivery_address, delivery_location, coupon_code=None) -> Order:
    # 1. Load cart from Redis
    # 2. Validate cart is not empty
    # 3. Snapshot prices into OrderItem records
    # 4. Calculate delivery fee via PostGIS distance
    # 5. Apply coupon if provided
    # 6. Create Order + OrderItems in a single atomic transaction
    # 7. Clear cart from Redis
    # 8. Trigger notification tasks (async via Celery)
    # 9. Return order
```

**Step 3.4 — Status transition validator**
```python
VALID_TRANSITIONS = {
    'pending':    ['confirmed', 'cancelled'],
    'confirmed':  ['preparing', 'cancelled'],
    'preparing':  ['ready'],
    'ready':      ['picked_up'],
    'picked_up':  ['delivered'],
    'delivered':  [],
    'cancelled':  [],
}

def transition_order(order, new_status, actor) -> Order:
    if new_status not in VALID_TRANSITIONS[order.status]:
        raise ValidationError({'status': 'ORDER_INVALID_TRANSITION'})
    # Verify actor has permission for this transition
    # Update status, save, trigger signal
```

**Step 3.5 — Order signals**
```python
# apps/orders/signals.py
@receiver(post_save, sender=Order)
def on_order_status_change(sender, instance, **kwargs):
    if instance.tracker.has_changed('status'):
        # 1. Fire Celery notification task
        # 2. Publish to Redis for FastAPI tracking service
        redis_client.publish(
            f'order:{instance.id}:status',
            json.dumps({'status': instance.status, 'ts': time.time()})
        )
```
Use `django-model-utils` FieldTracker to detect status changes.

---

### PHASE 4 — Payments
**Goal: orders can be paid via Stripe or Iyzico. Webhooks confirm payment.**

**Step 4.1 — Payment model**
```
provider, provider_ref (unique, indexed), amount, status, paid_at
```

**Step 4.2 — Stripe integration**
- `POST /api/v1/payments/initiate/` — creates PaymentIntent, returns `client_secret` to frontend
- `POST /api/v1/payments/stripe/webhook/` — verifies `stripe.Webhook.construct_event()` signature, confirms payment, transitions order to `confirmed`
- **Never process a webhook without signature verification**

**Step 4.3 — Idempotency**
All Stripe API calls must include an `idempotency_key` equal to `f"order-{order.id}"` to prevent double charges on network retries.

**Step 4.4 — Auto-cancel task**
```python
# Triggered at order creation, executes 15 minutes later
@app.task
def auto_cancel_unpaid_order(order_id):
    order = Order.objects.get(id=order_id)
    if order.status == 'pending' and not hasattr(order, 'payment'):
        transition_order(order, 'cancelled', actor='system')
```

---

### PHASE 5 — Real-Time Tracking (FastAPI)
**Goal: customers see their driver move on a map in real time.**

**Step 5.1 — FastAPI app skeleton**
Health check at `GET /health`. Redis connection pool opened on app startup via `lifespan`.

**Step 5.2 — JWT validation**
```python
# tracking/services/auth.py
def verify_token(token: str) -> dict:
    """Decode JWT using the same SECRET_KEY as Django."""
    return jose.jwt.decode(token, settings.SECRET_KEY, algorithms=['HS256'])
```

**Step 5.3 — Driver location endpoint**
```
POST /driver/location
Authorization: Bearer <token>
{ "order_id": "uuid", "lat": 37.87, "lng": 32.49, "bearing": 270 }
```
Publishes to Redis channel `order:{order_id}:location`.

**Step 5.4 — Customer WebSocket**
```
WS /ws/order/{order_id}?token=<access_token>
```
- Verify token and order ownership on connect
- Subscribe to `order:{order_id}:location` and `order:{order_id}:status`
- Forward all messages to WebSocket
- Close gracefully when order reaches `delivered`

**Step 5.5 — ETA service**
```python
# tracking/services/eta.py
def estimate_eta(driver_lat, driver_lng, dest_lat, dest_lng) -> int:
    """Returns estimated minutes. Uses geodesic distance / avg speed (30 km/h urban)."""
```

---

### PHASE 6 — Promotions
**Goal: coupon codes and restaurant offers work at checkout.**

Build `apps/promotions/` with:
- `Coupon`, `CouponUsage`, `RestaurantOffer` models
- `validate_coupon(code, user, cart)` service — returns `(coupon, None)` or `(None, error_code)`
- `apply_coupon(coupon, subtotal, delivery_fee)` service — returns discount dict
- `POST /api/v1/promotions/coupons/validate/` endpoint
- Integration into `create_order()` (single `coupon_code` param — service handles the rest)

Coupon error codes must be explicit strings, not generic 400s:
`COUPON_NOT_FOUND`, `COUPON_EXPIRED`, `COUPON_INACTIVE`, `COUPON_USAGE_EXHAUSTED`, `COUPON_USER_LIMIT_REACHED`, `COUPON_MIN_ORDER_NOT_MET`, `COUPON_WRONG_RESTAURANT`, `COUPON_FIRST_ORDER_ONLY`

---

### PHASE 7 — Reviews & Notifications
**Goal: customers can review after delivery. FCM notifications fire on all key events.**

**Reviews:**
- `POST /api/v1/orders/{id}/review/` — only allowed after `delivered` status
- Async Celery task recalculates `RestaurantProfile.avg_rating` after each review

**Notifications (apps/notifications/):**
```python
# Wrap FCM and Twilio behind a consistent interface
class NotificationService:
    def send_push(self, user_id, title, body, data=None): ...
    def send_sms(self, phone, message): ...
    def send_email(self, to, subject, template, context): ...
```
All notification calls go through this service. Never call FCM or Twilio directly from views or signals.

---

### PHASE 8 — Production Hardening
**Only start this phase when all previous phases have passing tests.**

- Rate limiting: `django-ratelimit`. Auth endpoints: 10/min. Order endpoints: 30/min.
- `django-axes` brute-force protection: lock after 5 failed login attempts
- Security headers: `django-csp`, `X-Frame-Options`, `X-Content-Type-Options`
- Sentry error tracking configured in `settings/production.py`
- N+1 query audit: run `django-silk` in staging, fix every endpoint with `select_related`/`prefetch_related`
- Load test with Locust: 500 concurrent users, all order endpoints must respond under 500ms p95

---

## DOCKER COMPOSE

```yaml
# docker-compose.yml
services:
  django:
    build: ./backend
    command: python manage.py runserver 0.0.0.0:8000
    volumes: [./backend:/app]
    ports: ["8000:8000"]
    depends_on: [postgres, redis]
    env_file: .env

  fastapi:
    build: ./tracking
    command: uvicorn main:app --reload --host 0.0.0.0 --port 8001
    volumes: [./tracking:/app]
    ports: ["8001:8001"]
    depends_on: [redis]
    env_file: .env

  celery:
    build: ./backend
    command: celery -A core worker -l info -Q default,high_priority,low_priority
    depends_on: [postgres, redis]
    env_file: .env

  celery-beat:
    build: ./backend
    command: celery -A core beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
    depends_on: [postgres, redis]
    env_file: .env

  postgres:
    image: postgis/postgis:15-3.3
    volumes: [pgdata:/var/lib/postgresql/data]
    environment:
      POSTGRES_DB: fooddelivery
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: ${DB_PASSWORD}

  redis:
    image: redis:7-alpine
    volumes: [redisdata:/data]

volumes:
  pgdata:
  redisdata:
```

---

## ENVIRONMENT VARIABLES (.env.example)

```env
# Django
SECRET_KEY=change-me-in-production
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=postgis://postgres:password@postgres:5432/fooddelivery
REDIS_URL=redis://redis:6379/0

# JWT
ACCESS_TOKEN_LIFETIME_MINUTES=15
REFRESH_TOKEN_LIFETIME_DAYS=7

# Cloudflare R2
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=
R2_ACCOUNT_ID=
R2_CUSTOM_DOMAIN=

# Stripe
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...

# Iyzico
IYZICO_API_KEY=
IYZICO_SECRET_KEY=
IYZICO_BASE_URL=https://sandbox.iyzipay.com

# Twilio
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_FROM_NUMBER=

# Firebase FCM
FIREBASE_CREDENTIALS_JSON=

# Sentry
SENTRY_DSN=
```

---

## HOW TO USE THIS PROMPT

1. Start a new Claude Code session (or any AI coding agent session)
2. Paste this entire file as the first message
3. Attach `food_delivery_backend_spec.docx` as reference
4. Say: **"Start Phase 1. Build the project scaffold and custom User model. Do not run any migrations until I confirm the User model is correct."**
5. Review each phase output before confirming the next phase
6. After each phase: run `pytest` and confirm all tests pass before proceeding

---

## REFERENCE

Full architecture specification, data models, API contracts, business rules, and deployment instructions are in the accompanying file:
**`food_delivery_backend_spec.docx`**

When in doubt about any design decision, the spec document takes precedence over this prompt.
