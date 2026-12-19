from pydantic import Field, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..settings import ENV_FILE  # noqa: F401


class QdrantConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QDRANT_")

    host: str = "localhost"
    port: int = 6333
    api_key: SecretStr | None = Field(default=None, description="API ключ Qdrant")
    timeout: PositiveInt = Field(default=30, description="Таймаут запросов в секундах")

    collection: str = Field(default="kb_chunks", description="Базовое имя коллекции фрагментов")
    bm25_language: str = Field(
        default="russian", description="Язык стемминга и стоп-слов серверного BM25"
    )

    @property
    def url(self) -> str:
        """Выполняет действие `url`, чтобы поддержать основной сценарий модуля."""
        return f"http://{self.host}:{self.port}"


qdrant_config = QdrantConfig()
