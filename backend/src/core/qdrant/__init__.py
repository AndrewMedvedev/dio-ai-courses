from qdrant_client import AsyncQdrantClient

from .config import qdrant_config

qdrant_client = AsyncQdrantClient(
    url=str(qdrant_config.url),
    api_key=qdrant_config.api_key.get_secret_value() if qdrant_config.api_key else None,
    timeout=qdrant_config.timeout,
    cloud_inference=True,
)
