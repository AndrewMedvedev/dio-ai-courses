from openai import AsyncOpenAI

from .config import aitunnel_config, proxy_api_config, yandex_cloud_config

ai_tunnel_client = AsyncOpenAI(
    api_key=aitunnel_config.key,
    base_url=aitunnel_config.base_url,
    max_retries=0,
    timeout=340,
)


# ai_tunnel_client = AsyncOpenAI(
#     api_key="nigga",
#     base_url="http://10.1.50.65:1234/v1",
#     max_retries=0,
#     timeout=3400,
# )

proxy_api_client = AsyncOpenAI(
    api_key=proxy_api_config.key,
    base_url=proxy_api_config.base_url,
    max_retries=0,
    timeout=3400,
)

__all__ = [
    "ai_tunnel_client",
    "aitunnel_config",
    "proxy_api_client",
    "proxy_api_config",
    "yandex_cloud_config",
]
