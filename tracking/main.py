"""FastAPI tracking service — real-time driver location via WebSockets."""
from contextlib import asynccontextmanager
from fastapi import FastAPI

from prometheus_fastapi_instrumentator import Instrumentator
from tracking.services.redis_client import redis_client
from tracking.routers import driver, tracking, internal


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Open Redis connection pool
    await redis_client.connect()
    yield
    # Shutdown: Close Redis connection pool
    await redis_client.close()


app = FastAPI(
    title="Food Delivery Tracking Service",
    description="Real-time driver location streaming via WebSockets",
    version="1.0.0",
    lifespan=lifespan,
)

# Instrument app for Prometheus metrics
Instrumentator().instrument(app).expose(app, endpoint="/metrics")

# Register routers
app.include_router(driver.router)
app.include_router(tracking.router)
app.include_router(internal.router)


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "tracking"}
