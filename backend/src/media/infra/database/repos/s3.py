# pyright: reportGeneralTypeIssues=false

from typing import Any, BinaryIO

import base64
import binascii
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from aiobotocore.client import AioBaseClient
from aiobotocore.session import get_session
from botocore.exceptions import ClientError

from src.core.s3.config import S3Config

from ....application.dtos import ObjectMeta
from ....application.repos import AsyncReadable
from ....domain.exceptions import S3NotFoundError

_MIN_CHUNK_SIZE = 5 * 1024 * 1024


class S3Client:
    def __init__(self, config: S3Config) -> None:
        self._config = config
        self.session = get_session()

    @asynccontextmanager
    async def get_client(self) -> AsyncIterator[AioBaseClient]:
        async with self.session.create_client(
            service_name=self._config.service_name,
            endpoint_url=self._config.endpoint_url,
            aws_access_key_id=self._config.access_key,
            aws_secret_access_key=self._config.secret_key,
            region_name="us-east-1",
        ) as client:
            yield client

    async def upload(self, file: BinaryIO, storage_key: str, content_type: str) -> None:
        async with self.get_client() as client:
            await client.put_object(
                Bucket=self._config.bucket,
                Body=file,
                Key=storage_key,
                ContentType=content_type,
            )

    async def delete(self, storage_key: str) -> None:
        async with self.get_client() as client:
            await client.delete_object(Bucket=self._config.bucket, Key=storage_key)

    async def create_upload_url(
        self,
        storage_key: str,
        content_type: str,
        checksum: str | None = None,
        expires_in: int = 3600,
    ) -> str:
        async with self.get_client() as client:
            return await client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._config.bucket,
                    "Key": storage_key,
                    "ContentType": content_type,
                    **(
                        {
                            "ChecksumSHA256": base64.b64encode(bytes.fromhex(checksum)).decode(
                                "ascii"
                            )
                        }
                        if checksum
                        else {}
                    ),
                },
                ExpiresIn=expires_in,
                HttpMethod="PUT",
            )

    async def create_download_url(self, storage_key: str, expires_in: int = 3600) -> str:
        async with self.get_client() as client:
            return await client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._config.bucket, "Key": storage_key},
                ExpiresIn=expires_in,
                HttpMethod="GET",
            )

    @staticmethod
    def _checksum_to_hex(checksum: str | None) -> str | None:
        if checksum is None:
            return None
        try:
            return base64.b64decode(checksum, validate=True).hex()
        except binascii.Error, ValueError:
            return checksum

    async def get_metadata(self, storage_key: str) -> ObjectMeta:
        try:
            async with self.get_client() as client:
                response = await client.head_object(Bucket=self._config.bucket, Key=storage_key)
                return ObjectMeta(
                    size=response["ContentLength"],
                    content_type=response["ContentType"],
                    last_modified=response["LastModified"],
                    checksum=self._checksum_to_hex(response.get("ChecksumSHA256")),
                )
        except ClientError:
            raise S3NotFoundError(f"Object with key {storage_key!r}") from None

    async def upload_stream(
        self,
        file_stream: AsyncReadable,
        storage_key: str,
        mime_type: str,
        chunk_size: int = _MIN_CHUNK_SIZE,
    ) -> None:
        """Потоковая загрузка через Multipart upload."""

        if chunk_size < _MIN_CHUNK_SIZE:
            raise ValueError("chunk_size must be at least 5 MiB for S3 multipart upload.")

        async with self.get_client as client:
            response = await client.create_multipart_upload(
                Bucket=self._config.bucket,
                Key=storage_key,
                ContentType=mime_type,
            )

            upload_id = response["UploadId"]
            parts: list[dict[str, Any]] = []

            try:
                part_number = 1

                while chunk := await file_stream.read(chunk_size):
                    part = await client.upload_part(
                        Bucket=self._config.bucket,
                        Key=storage_key,
                        UploadId=upload_id,
                        PartNumber=part_number,
                        Body=chunk,
                    )

                    parts.append({"ETag": part["ETag"], "PartNumber": part_number})
                    part_number += 1

                if not parts:
                    await client.abort_multipart_upload(
                        Bucket=self._config.bucket,
                        Key=storage_key,
                        UploadId=upload_id,
                    )

                    await client.put_object(
                        Bucket=self._config.bucket,
                        Key=storage_key,
                        ContentType=mime_type,
                        Body=b"",
                    )
                    return

                await client.complete_multipart_upload(
                    Bucket=self._config.bucket,
                    Key=storage_key,
                    UploadId=upload_id,
                    MultipartUpload={"Parts": parts},
                )

            except Exception:
                await client.abort_multipart_upload(
                    Bucket=self._config.bucket,
                    Key=storage_key,
                    UploadId=upload_id,
                )
                raise

    async def download_stream(
        self,
        storage_key: str,
        chunk_size: int = _MIN_CHUNK_SIZE,
    ) -> AsyncIterator[bytes]:
        """Потоковое чтение объекта из S3."""

        stack = AsyncExitStack()

        try:
            client = await stack.enter_async_context(self.get_client())
            response = await client.get_object(Bucket=self._config.bucket, Key=storage_key)

            body = response["Body"]

            try:
                while chunk := await body.read(chunk_size):
                    yield chunk
            finally:
                body.close()
        finally:
            await stack.aclose()
