from uuid import UUID

import aiohttp
from aiohttp import ClientError, ClientTimeout
from ddf.application.utils import NotFoundError

from src.courses.infra.services import course_client
from src.media.application.dtos import PresignedDownloadResponse
from src.shared.infra.services import SrvBaseError


async def get_presigned_download_url(stored_object_id: UUID) -> PresignedDownloadResponse | None:
    async with course_client._get_token_session() as session:  # noqa: SLF001
        try:
            result = await session.get(url=f"/api/v1/{stored_object_id}/presigned-download")
            result.raise_for_status()
            response = await result.json()
            return PresignedDownloadResponse.model_validate(response)
        except:  # noqa: E722
            return None


async def download_file(stored_object_id: UUID) -> bytes:
    presigned = await get_presigned_download_url(stored_object_id)
    if presigned is None:
        raise NotFoundError("Не удалось получить ссылку на файл")

    try:
        async with (
            aiohttp.ClientSession(timeout=ClientTimeout(total=120)) as session,
            session.get(presigned.download_url) as response,
        ):
            response.raise_for_status()
            return await response.read()

    except (TimeoutError, ClientError) as error:
        raise SrvBaseError(f"File download failed: {type(error).__name__}") from error
