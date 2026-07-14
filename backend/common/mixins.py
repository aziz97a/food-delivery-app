"""Shared model mixins used across all apps."""
from django.db import models


class TimestampMixin(models.Model):
    """Adds created_at and updated_at fields to any model.
    
    All models in the project MUST inherit from this mixin
    to ensure consistent timestamp tracking.
    """
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
