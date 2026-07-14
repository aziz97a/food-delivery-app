"""Tracking service configuration."""
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    SECRET_KEY: str
    REDIS_URL: str = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
    CORE_API_URL: str = os.getenv('CORE_API_URL', 'http://django:8000')
    DEPLOYMENT_ENV: str = os.getenv('DEPLOYMENT_ENV', 'development')
    INTERNAL_SERVICE_TOKEN: str = os.getenv('INTERNAL_SERVICE_TOKEN', '')

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / '.env',
        extra='ignore',
    )

    def model_post_init(self, __context):
        if self.DEPLOYMENT_ENV.lower() != 'production':
            return
        if self.SECRET_KEY in {'', 'dev-secret-key', 'change-me-in-production'}:
            raise ValueError('SECRET_KEY must be configured for production tracking.')
        if not self.INTERNAL_SERVICE_TOKEN:
            raise ValueError('INTERNAL_SERVICE_TOKEN must be configured for production tracking.')


settings = Settings()
