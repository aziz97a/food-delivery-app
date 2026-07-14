"""Pydantic schemas for the tracking service."""
from pydantic import BaseModel


class LocationUpdate(BaseModel):
    """Driver location update payload."""
    order_id: str
    lat: float
    lng: float
    bearing: float = 0.0


class StatusEvent(BaseModel):
    """Order status event payload."""
    order_id: str
    status: str
    message: str = ""
