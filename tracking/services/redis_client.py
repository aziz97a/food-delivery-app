import redis.asyncio as aioredis
from tracking.config import settings


class RedisClient:
    """Async Redis wrapper managing connection pool for pub/sub."""
    
    def __init__(self):
        self.client = None

    async def connect(self):
        """Initialize the connection client."""
        self.client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    async def close(self):
        """Close connection client."""
        if self.client:
            await self.client.close()


redis_client = RedisClient()
